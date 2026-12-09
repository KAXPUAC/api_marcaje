import base64
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import oracledb

import main
from oracleug.models.dynamics import Dynamics
from oracleug.models.pkg_personal import PkgPersonal
from oracleug.ora_db import (
    ODBDirection,
    ODBFunctionType,
    ODBType,
    Oradb,
    is_oracle_error,
)
from oracleug.scripts.fotografia import FotografiaOracle
from oracleug.scripts.reconocimiento import Reconocimiento
from oracleug.utils.params import params
from schemas.foto import Fotografia
from schemas.labs import CarrerasAlumnos
from services import attendance_service, auth_service, foto_service
from services.sync_service import SyncService
from v1.router.api import foto as foto_router
from v1.router.api import laboratorio as lab_router
from v1.router.api import people as people_router
from v1.router.api import sync as sync_router


class FakeVar:
    def __init__(self, ora_type, value=None):
        self.ora_type = ora_type
        self._value = value

    def setvalue(self, _pos, value):
        self._value = value

    def getvalue(self):
        return self._value


class FakeRefCursor:
    def __init__(self, columns, rows):
        self.description = [(col,) for col in columns]
        self._rows = list(rows)

    def __iter__(self):
        return iter(self._rows)

    def fetchall(self):
        return list(self._rows)


class FakeCursor:
    def __init__(self, *, out_values=None, callfunc_return=None, query_description=None, query_rows=None):
        self.out_values = out_values or {}
        self.callfunc_return = callfunc_return
        self.description = [(col,) for col in query_description] if query_description else None
        self._query_rows = list(query_rows or [])
        self._vars = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    def __iter__(self):
        return iter(self._query_rows)

    def var(self, ora_type):
        var = FakeVar(ora_type)
        self._vars.append(var)
        return var

    def callproc(self, _name, send_param):
        for idx, value in self.out_values.items():
            send_param[idx].setvalue(0, value)

    def callfunc(self, name, return_type, parameters):
        for idx, value in self.out_values.items():
            parameters[idx].setvalue(0, value)
        return self.callfunc_return

    def execute(self, _query, send_params):
        for idx, value in self.out_values.items():
            send_params[idx].setvalue(0, value)


class FakeConnection:
    def __init__(self, cursor: FakeCursor):
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def _make_oradb_with_cursor(fake_cursor: FakeCursor) -> Oradb:
    db = Oradb.__new__(Oradb)
    db.pool = None
    db.connection = None
    db.transaction = False
    fake_conn = FakeConnection(fake_cursor)
    db.connect = lambda transaction=False: setattr(db, "connection", fake_conn)
    return db


def _make_request(ip: str = "10.0.0.1"):
    return SimpleNamespace(state=SimpleNamespace(client_ip=ip))


class TestOradbNormalization(unittest.TestCase):
    def test_execute_procedure_outer_keys_uppercase_and_retval_inner_nombre_funcion(self):
        raw_bytes = b"img-bytes"
        refcursor = FakeRefCursor(
            columns=["COD_CARRERA", "NOMBRE_CARRERA", "FOTO_BINARIA"],
            rows=[("ISC", "Ingenieria", raw_bytes)],
        )
        fake_cursor = FakeCursor(
            out_values={
                1: "0",
                2: "Consulta exitosa",
                3: "Mensaje laboratorio",
                4: refcursor,
            }
        )
        db = _make_oradb_with_cursor(fake_cursor)

        parametros = [
            params("PCARNET", "20240001", ODBType.VARCHAR2, ODBDirection.IN),
            params("psqlcode", "", ODBType.PSQLCODE, ODBDirection.OUT),
            params("Pmensaje", "", ODBType.VARCHAR2, ODBDirection.OUT),
            params("pmensaje_lab", "", ODBType.VARCHAR2, ODBDirection.OUT),
            params("Retval", "", ODBType.SYS_REFCURSOR, ODBDirection.OUT),
        ]

        result = db.execute_procedure("PKG_TEST.PROC", parametros)

        self.assertEqual(set(result.keys()), {"PSQLCODE", "PMENSAJE", "PMENSAJE_LAB", "RETVAL"})
        self.assertEqual(result["PSQLCODE"], "0")
        self.assertEqual(result["PMENSAJE"], "Consulta exitosa")
        self.assertEqual(result["PMENSAJE_LAB"], "Mensaje laboratorio")
        self.assertEqual(
            result["RETVAL"],
            [
                {
                    "Cod_Carrera": "ISC",
                    "Nombre_Carrera": "Ingenieria",
                    "Foto_Binaria": base64.b64encode(raw_bytes).decode("utf-8"),
                }
            ],
        )

    def test_execute_function_string_keeps_outer_keys_uppercase(self):
        fake_cursor = FakeCursor(
            out_values={1: "Entrada registrada", 2: 0},
            callfunc_return="OK",
        )
        db = _make_oradb_with_cursor(fake_cursor)

        parametros = [
            params("PCODPERS", "123", ODBType.VARCHAR2, ODBDirection.IN),
            params("PMENSAJE", "", ODBType.VARCHAR2, ODBDirection.OUT),
            params("PSQLCODE", "", ODBType.NUMBER, ODBDirection.OUT),
        ]

        result = db.execute_function("PKG_PERSONAL.INGRESO_PERSONAL", parametros, ODBFunctionType.STRING)

        self.assertEqual(
            result,
            {
                "RETORNO_FUNCION": "OK",
                "PMENSAJE": "Entrada registrada",
                "PSQLCODE": 0,
            },
        )

    def test_execute_function_number_and_none_default(self):
        db_ok = _make_oradb_with_cursor(FakeCursor(callfunc_return=1))
        result_ok = db_ok.execute_function("PKG_CI.AUTENTICARADMINISTRATIVO", [], ODBFunctionType.NUMBER)
        self.assertEqual(result_ok, {"RETORNO_FUNCION": 1})

        db_none = _make_oradb_with_cursor(FakeCursor(callfunc_return=None))
        result_none = db_none.execute_function("PKG_CI.AUTENTICARADMINISTRATIVO", [], ODBFunctionType.NUMBER)
        self.assertEqual(result_none, {"RETORNO_FUNCION": None})

    def test_execute_function_cursor_outer_uppercase_inner_nombre_funcion(self):
        refcursor = FakeRefCursor(
            columns=["NOMBRE_FUNCION", "TIPO_USUARIO"],
            rows=[("fn_demo", "Administrativo")],
        )
        fake_cursor = FakeCursor(out_values={0: "0"}, callfunc_return=refcursor)
        db = _make_oradb_with_cursor(fake_cursor)

        parametros = [params("PSQLCODE", "", ODBType.PSQLCODE, ODBDirection.OUT)]
        result = db.execute_function("PKG_TEST.FN_CURSOR", parametros, ODBFunctionType.CURSOR)

        self.assertEqual(
            result,
            {
                "RETORNO_FUNCION": [{"Nombre_Funcion": "fn_demo", "Tipo_Usuario": "Administrativo"}],
                "PSQLCODE": "0",
            },
        )

    def test_execute_query_select_and_dynamic_out_vars(self):
        select_cursor = FakeCursor(
            query_description=["CORRELATIVO", "TIPO_USUARIO"],
            query_rows=[(101, "Administrativo")],
        )
        db_select = _make_oradb_with_cursor(select_cursor)
        self.assertEqual(
            db_select.execute_query("SELECT 1 FROM DUAL", []),
            [{"Correlativo": 101, "Tipo_Usuario": "Administrativo"}],
        )

        out_cursor = FakeCursor(out_values={0: "0"})
        db_out = _make_oradb_with_cursor(out_cursor)
        out_params = [{"nombre": "psqlcode", "valor": "", "tipo": ODBType.PSQLCODE, "direccion": "OUT"}]
        self.assertEqual(
            db_out.execute_query("BEGIN :1 := '0'; END;", out_params),
            [{"PSQLCODE": "0"}],
        )

    def test_execute_query_long_raw_in_uses_db_type_long_raw_var(self):
        captured_params = []
        update_cursor = FakeCursor()
        original_execute = update_cursor.execute

        def capture_execute(query, send_params):
            captured_params.append((query, send_params))
            return original_execute(query, send_params)

        update_cursor.execute = capture_execute
        db = _make_oradb_with_cursor(update_cursor)
        payload = b"\xff\xd8\xff\xe0fake-jpeg"
        parametros = [
            {"nombre": "foto", "valor": payload, "tipo": ODBType.LONG_RAW, "direccion": ODBDirection.IN},
            {"nombre": "correlativo", "valor": 55, "tipo": ODBType.INT, "direccion": ODBDirection.IN},
        ]

        result = db.execute_query("UPDATE T SET FOTO = :1 WHERE ID = :2", parametros)
        self.assertIsNone(result)
        self.assertEqual(len(captured_params), 1)
        sent = captured_params[0][1]
        self.assertIsInstance(sent[0], FakeVar)
        self.assertEqual(sent[0].ora_type, oracledb.DB_TYPE_LONG_RAW)
        self.assertEqual(sent[0].getvalue(), payload)
        self.assertEqual(sent[1], 55)

    def test_is_oracle_error_helper(self):
        self.assertTrue(is_oracle_error({"OOPS": "Error interno consultando Oracle"}))
        self.assertTrue(is_oracle_error({"Oops": "Error"}))
        self.assertFalse(is_oracle_error({"RETVAL": [], "PSQLCODE": "0"}))
        self.assertFalse(is_oracle_error([]))
        self.assertFalse(is_oracle_error(None))

    def test_models_isolate_oradb_instances(self):
        with patch("oracleug.models.pkg_personal.Oradb", side_effect=[MagicMock(), MagicMock()]):
            p1 = PkgPersonal()
            p2 = PkgPersonal()
            self.assertIsNot(p1._PkgPersonal__con, p2._PkgPersonal__con)

        with patch("oracleug.models.dynamics.Oradb", side_effect=[MagicMock(), MagicMock()]):
            d1 = Dynamics()
            d2 = Dynamics()
            self.assertIsNot(d1._Dynamics__con, d2._Dynamics__con)


class TestScriptsValidations(unittest.TestCase):
    def test_get_foto_bytes_raises_on_oracle_error_and_reads_nombre_funcion(self):
        foto_db = FotografiaOracle.__new__(FotografiaOracle)
        foto_db._FotografiaOracle__con = MagicMock()
        foto_db._FotografiaOracle__con.execute_query.return_value = {"OOPS": "Error interno consultando Oracle"}

        with self.assertRaises(RuntimeError):
            foto_db.get_foto_bytes(123)

        expected = b"jpeg-data"
        foto_db._FotografiaOracle__con.execute_query.return_value = [
            {"Foto": base64.b64encode(expected).decode("utf-8")}
        ]
        self.assertEqual(foto_db.get_foto_bytes(123), expected)

    def test_grabar_foto_raises_on_oracle_error_and_sends_long_raw(self):
        foto_db = FotografiaOracle.__new__(FotografiaOracle)
        foto_db._FotografiaOracle__con = MagicMock()
        foto_db._FotografiaOracle__con.execute_query.return_value = {"OOPS": "Error interno consultando Oracle"}

        with self.assertRaises(RuntimeError):
            foto_db.grabar_foto(b"bytes", 99)

        foto_db._FotografiaOracle__con.execute_query.return_value = None
        foto_db.grabar_foto(b"bytes", 99)
        _, kwargs = foto_db._FotografiaOracle__con.execute_query.call_args
        self.assertEqual(kwargs["params"][0]["tipo"], ODBType.LONG_RAW)
        self.assertEqual(kwargs["params"][0]["valor"], b"bytes")
        self.assertEqual(kwargs["params"][1]["valor"], 99)

    def test_reconocimiento_raises_on_oracle_error(self):
        rec = Reconocimiento.__new__(Reconocimiento)
        rec._Reconocimiento__con = MagicMock()
        rec._Reconocimiento__con.execute_query.return_value = {"OOPS": "Error interno consultando Oracle"}

        with self.assertRaises(RuntimeError):
            rec.get_datos_usuario("100")


class TestAuthServiceValidations(unittest.TestCase):
    def test_login_api_raises_500_on_oracle_error_in_user_lookup(self):
        with patch.object(auth_service, "__empleados", create=True) as mock_emp:
            mock_emp.get_usuario_por_usuario.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx:
                auth_service.login_api("jdoe", "secret")
            self.assertEqual(ctx.exception.status_code, 500)

    def test_login_api_raises_500_on_oracle_error_in_autenticar(self):
        with (
            patch.object(auth_service, "__empleados", create=True) as mock_emp,
            patch.object(auth_service, "__pkg_ci", create=True) as mock_pkg_ci,
        ):
            mock_emp.get_usuario_por_usuario.return_value = [{"Usuario": "JDOE", "Correlativo": 10}]
            mock_pkg_ci.autenticar_administrativo.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx:
                auth_service.login_api("jdoe", "secret")
            self.assertEqual(ctx.exception.status_code, 500)

    def test_login_api_accepts_uppercase_retorno_funcion(self):
        with (
            patch.object(auth_service, "__empleados", create=True) as mock_emp,
            patch.object(auth_service, "__pkg_ci", create=True) as mock_pkg_ci,
            patch.object(auth_service, "_create_auth_tokens", return_value={"access_token": "tok"}) as mock_tokens,
        ):
            mock_emp.get_usuario_por_usuario.return_value = [{"Usuario": "JDOE", "Correlativo": 10}]
            mock_pkg_ci.autenticar_administrativo.return_value = {"RETORNO_FUNCION": 1}
            response = auth_service.login_api("jdoe", "secret")
            self.assertEqual(response, {"access_token": "tok"})
            mock_tokens.assert_called_once()

    def test_refresh_access_token_raises_500_on_oracle_error_without_revoking(self):
        with (
            patch.object(auth_service, "decode_refresh_token", return_value={"username": "JDOE", "jti": "j1", "exp": 9999999999}),
            patch.object(auth_service, "_is_active_refresh_token", return_value=True),
            patch.object(auth_service, "_revoke_refresh_token") as mock_revoke,
            patch.object(auth_service, "__empleados", create=True) as mock_emp,
        ):
            mock_emp.get_usuario_por_usuario.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx:
                auth_service.refresh_access_token("refresh-token")
            self.assertEqual(ctx.exception.status_code, 500)
            mock_revoke.assert_not_called()

    def test_facial_and_social_login_raise_500_on_oracle_error(self):
        with patch.object(auth_service, "__empleados", create=True) as mock_emp:
            mock_emp.get_usuario_por_correlativo.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx_facial:
                auth_service.facial_login("123")
            self.assertEqual(ctx_facial.exception.status_code, 500)

            mock_emp.get_usuario_por_email.return_value = {"OOPS": "Error interno consultando Oracle"}
            with patch.object(auth_service, "_verify_google_token", return_value="user@example.com"):
                with self.assertRaises(HTTPException) as ctx_social:
                    auth_service.social_login("google", "id-tok")
                self.assertEqual(ctx_social.exception.status_code, 500)


class TestAttendanceAndSyncValidations(unittest.TestCase):
    def test_build_attendance_response_uppercase_and_oops(self):
        usuario = {"Codpers": "00123"}
        resp = attendance_service.build_attendance_response(
            {"RETORNO_FUNCION": "OK", "PMENSAJE": "Entrada registrada", "PSQLCODE": 0},
            usuario,
            "Administrativo",
            departamento="0306",
        )
        self.assertTrue(resp.marcado)
        self.assertTrue(resp.abrir_puerta)
        self.assertEqual(resp.retorno_funcion, "OK")
        self.assertEqual(resp.mensaje, "Entrada registrada")
        self.assertEqual(resp.psqlcode, 0)

        with self.assertRaises(HTTPException) as ctx:
            attendance_service.build_attendance_response(
                {"OOPS": "Error interno consultando Oracle"},
                usuario,
                "Administrativo",
            )
        self.assertEqual(ctx.exception.status_code, 500)

    def test_require_codpers_rejects_empty(self):
        self.assertEqual(attendance_service.require_codpers({"Codpers": " 987 "}), "987")
        for invalid in ({}, {"Codpers": None}, {"Codpers": "   "}):
            with self.assertRaises(HTTPException) as ctx:
                attendance_service.require_codpers(invalid)
            self.assertEqual(ctx.exception.status_code, 422)

    def test_sync_service_rejects_missing_foto(self):
        with self.assertRaises(ValueError):
            SyncService._procesar_empleado(
                {
                    "Correlativo": 1,
                    "Coddepa": "0306",
                    "Foto": None,
                    "Nombre": "Ana",
                    "Departamento": "TI",
                }
            )


class TestRouterValidations(unittest.TestCase):
    def test_sync_get_departamentos_uses_uppercase_retval_and_rejects_oops(self):
        rows = [{"Cod_Depa": "0306", "Nombre_Departamento": "Informatica"}]
        with patch.object(sync_router, "Dynamics") as mock_dyn_cls:
            mock_dyn = mock_dyn_cls.return_value
            mock_dyn.obtener_departamentos.return_value = {"RETVAL": rows}
            self.assertEqual(sync_router.get_departamentos(current_user={"username": "API"}), rows)

            mock_dyn.obtener_departamentos.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx:
                sync_router.get_departamentos(current_user={"username": "API"})
            self.assertEqual(ctx.exception.status_code, 500)
            self.assertEqual(ctx.exception.detail, "Error consultando los departamentos en Oracle")

    def test_people_get_laboratorios_signature_psqlcode_and_oops(self):
        req = _make_request("192.168.1.50")
        with patch.object(people_router, "PkgLaboratorio") as mock_pkg_cls:
            mock_pkg = mock_pkg_cls.return_value
            mock_pkg.laboratorio_pertenece.return_value = {
                "PSQLCODE": "0",
                "RETVAL": [{"Cod_Laboratorio": 1, "Nombre_Lab": "Lab A"}],
            }

            result = people_router.get_laboratorios(req, current_user={"username": "jdoe"})
            mock_pkg_cls.assert_called_once_with(usuario="JDOE", ip="192.168.1.50")
            mock_pkg.laboratorio_pertenece.assert_called_once_with()
            self.assertEqual(result, [{"Cod_Laboratorio": 1, "Nombre_Lab": "Lab A"}])

            mock_pkg.laboratorio_pertenece.return_value = {
                "PSQLCODE": "1",
                "RETVAL": [{"Cod_Laboratorio": 1}],
            }
            self.assertEqual(people_router.get_laboratorios(req, current_user={"username": "jdoe"}), [])

            mock_pkg.laboratorio_pertenece.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx:
                people_router.get_laboratorios(req, current_user={"username": "jdoe"})
            self.assertEqual(ctx.exception.status_code, 500)

    def test_people_info_admin_and_info_doc_reject_oops(self):
        req = _make_request("10.0.0.2")
        with patch.object(people_router, "Empleados") as mock_emp_cls:
            mock_emp_cls.return_value.get_usuario_por_correlativo.return_value = {
                "OOPS": "Error interno consultando Oracle"
            }
            with self.assertRaises(HTTPException) as ctx:
                people_router.get_people(req, correlativo=123, current_user={"username": "jdoe"})
            self.assertEqual(ctx.exception.status_code, 500)

        with patch.object(people_router, "PkgPeople") as mock_people_cls:
            mock_people_cls.return_value.datosnopersonaltb.return_value = {
                "OOPS": "Error interno consultando Oracle"
            }
            with self.assertRaises(HTTPException) as ctx:
                people_router.get_doc(req, correlativo=123, current_user={"username": "jdoe"})
            self.assertEqual(ctx.exception.status_code, 500)

    def test_laboratorio_carreras_alumno(self):
        req = _make_request("10.0.0.3")
        with patch.object(lab_router, "PkgLaboratorio") as mock_pkg_cls:
            mock_pkg = mock_pkg_cls.return_value
            mock_pkg.carreras_alumno.return_value = {
                "PSQLCODE": 0,
                "RETVAL": [
                    {
                        "Carrera": "ISC",
                        "Nombre": "Ingenieria en Sistemas",
                        "Nombre_Corto": "ISC",
                        "Nombre_Ingles": "Systems Engineering",
                    }
                ],
            }

            result = lab_router.carreras_alumno(
                req,
                CarrerasAlumnos(Usuario=" jdoe ", Carnet=" 20240001 "),
                current_user={"username": "jdoe"},
            )
            mock_pkg_cls.assert_called_once_with(usuario="jdoe", ip="10.0.0.3")
            mock_pkg.carreras_alumno.assert_called_once_with(pcarnet="20240001")
            self.assertEqual(
                result,
                [
                    {
                        "Carrera": "ISC",
                        "Nombre": "Ingenieria en Sistemas",
                        "Nombre_Corto": "ISC",
                        "Nombre_Ingles": "Systems Engineering",
                    }
                ],
            )

            mock_pkg.carreras_alumno.return_value = {
                "PSQLCODE": "1",
                "RETVAL": [{"Carrera": "ISC"}],
            }
            self.assertEqual(
                lab_router.carreras_alumno(
                    req,
                    CarrerasAlumnos(Usuario="jdoe", Carnet="20240001"),
                    current_user={"username": "jdoe"},
                ),
                [],
            )

            invalid = lab_router.carreras_alumno(
                req,
                CarrerasAlumnos(Usuario="   ", Carnet=""),
                current_user={"username": "jdoe"},
            )
            self.assertEqual(invalid, {"Respuesta": "Parámetros no válidos"})

            mock_pkg.carreras_alumno.return_value = {"OOPS": "Error interno consultando Oracle"}
            with self.assertRaises(HTTPException) as ctx:
                lab_router.carreras_alumno(
                    req,
                    CarrerasAlumnos(Usuario="jdoe", Carnet="20240001"),
                    current_user={"username": "jdoe"},
                )
            self.assertEqual(ctx.exception.status_code, 500)


class TestFotoServiceAndRouter(unittest.TestCase):
    def test_decode_base64_image_handles_data_uri_and_invalid(self):
        raw = b"hello-image"
        b64 = base64.b64encode(raw).decode("ascii")
        self.assertEqual(foto_service.decode_base64_image(f"data:image/jpeg;base64,{b64}\n"), raw)

        for bad in ("", "   ", "no-es-base64!!!"):
            with self.assertRaises(HTTPException) as ctx:
                foto_service.decode_base64_image(bad)
            self.assertEqual(ctx.exception.status_code, 400)

    def test_upload_photo_success_and_unchanged(self):
        old_bytes = b"old-photo"
        new_bytes = b"new-photo"
        new_b64 = base64.b64encode(new_bytes).decode("ascii")

        with (
            patch.object(foto_service, "PkgCi") as mock_pkg_ci_cls,
            patch.object(foto_service, "FotografiaOracle") as mock_foto_cls,
        ):
            mock_pkg_ci_cls.return_value.correlativo.return_value = {"RETORNO_FUNCION": 42}
            mock_foto = mock_foto_cls.return_value
            mock_foto.get_foto_bytes.side_effect = [old_bytes, new_bytes]

            resp = foto_service.upload_photo("EMP01", new_b64)
            self.assertTrue(resp.actualizada)
            self.assertEqual(resp.correlativo, 42)
            mock_foto.grabar_foto.assert_called_once_with(new_bytes, 42)

            mock_foto.grabar_foto.reset_mock()
            mock_foto.get_foto_bytes.side_effect = [new_bytes]
            same_resp = foto_service.upload_photo("EMP01", new_b64)
            self.assertFalse(same_resp.actualizada)
            self.assertEqual(same_resp.correlativo, 42)
            mock_foto.grabar_foto.assert_not_called()

    def test_upload_photo_errors_404_and_500(self):
        b64 = base64.b64encode(b"img").decode("ascii")
        with patch.object(foto_service, "PkgCi") as mock_pkg_ci_cls:
            mock_pkg_ci_cls.return_value.correlativo.return_value = {"RETORNO_FUNCION": 0}
            with self.assertRaises(HTTPException) as ctx_404:
                foto_service.upload_photo("EMP01", b64)
            self.assertEqual(ctx_404.exception.status_code, 404)

            mock_pkg_ci_cls.return_value.correlativo.return_value = {"OOPS": "Error Oracle"}
            with self.assertRaises(HTTPException) as ctx_500:
                foto_service.upload_photo("EMP01", b64)
            self.assertEqual(ctx_500.exception.status_code, 500)

        with (
            patch.object(foto_service, "PkgCi") as mock_pkg_ci_cls,
            patch.object(foto_service, "FotografiaOracle") as mock_foto_cls,
        ):
            mock_pkg_ci_cls.return_value.correlativo.return_value = {"RETORNO_FUNCION": 99}
            mock_foto_cls.return_value.get_foto_bytes.side_effect = [None, None]
            with self.assertRaises(HTTPException) as ctx_missing_row:
                foto_service.upload_photo("EMP99", b64)
            self.assertEqual(ctx_missing_row.exception.status_code, 404)

    def test_foto_router_endpoints(self):
        raw = b"photo-bytes"
        b64 = base64.b64encode(raw).decode("ascii")
        correlativo_b64 = base64.b64encode(b"10").decode("ascii")
        with patch.object(foto_router, "FotografiaOracle") as mock_foto_cls:
            mock_foto_cls.return_value.get_foto_bytes.return_value = raw
            resp_bytes = foto_router.get_photo_bytes(
                correlativo_b64,
                current_user={"username": "jdoe"},
            )
            self.assertEqual(resp_bytes.body, raw)
            mock_foto_cls.return_value.get_foto_bytes.assert_called_once_with(correlativo=10)

            for bad_correlativo in (
                "",
                "no-es-base64!!!",
                base64.b64encode(b"abc").decode("ascii"),
                base64.b64encode(b"0").decode("ascii"),
                base64.b64encode(b"-5").decode("ascii"),
            ):
                with self.assertRaises(HTTPException) as ctx_bad:
                    foto_router.get_photo_bytes(bad_correlativo, current_user={"username": "jdoe"})
                self.assertEqual(ctx_bad.exception.status_code, 400)

            mock_foto_cls.return_value.get_foto_base64.return_value = b64
            resp_b64 = foto_router.get_photo_base64(
                correlativo_b64,
                current_user={"username": "jdoe"},
            )
            self.assertEqual(resp_b64.correlativo, 10)
            self.assertEqual(resp_b64.foto_base64, b64)
            mock_foto_cls.return_value.get_foto_base64.assert_called_once_with(10)

            with self.assertRaises(HTTPException) as ctx_bad_b64:
                foto_router.get_photo_base64("no-es-base64!!!", current_user={"username": "jdoe"})
            self.assertEqual(ctx_bad_b64.exception.status_code, 400)

        with patch.object(foto_router, "upload_photo") as mock_upload:
            mock_upload.return_value = foto_service.UploadPhotoResponse(
                actualizada=True,
                correlativo=10,
                mensaje="Fotografía actualizada correctamente",
            )
            resp_up = foto_router.subir_fotografia(
                Fotografia(CodigoEmpleado="EMP10", FotografiaB64=b64),
                current_user={"username": "jdoe"},
            )
            self.assertTrue(resp_up.actualizada)
            mock_upload.assert_called_once_with(codigo_empleado="EMP10", fotografia_b64=b64)


class TestLabAndFotoResponseContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = main.create_app(enable_docs=True)
        cls.app.dependency_overrides[auth_service.get_current_user] = lambda: {
            "username": "jdoe"
        }
        cls.client = TestClient(cls.app)

    def test_lab_buscar_alumno_and_carga_papel_response_models(self):
        with patch.object(lab_router, "PkgLaboratorio") as mock_pkg_cls:
            mock_pkg = mock_pkg_cls.return_value
            mock_pkg.buscar_alumno_lab.return_value = {
                "PSQLCODE": 0,
                "PCARNET_OUT": "20240001",
                "PAPELLIDO1": "PEREZ",
                "PAPELLIDO2": "LOPEZ",
                "PNOMBRE1": "JUAN",
                "PNOMBRE2": None,
                "PCORRELATIVO": 12345,
                "PCARRERA": "ISC",
                "PMENSAJE": "OK",
                "PAUTORIZA": "S",
                "PMENSAJE_LAB": "Autorizado",
            }
            resp = self.client.post(
                "/api/v1/lab/BuscarAlumno",
                json={"Usuario": "jdoe", "Carnet": "20240001"},
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(
                resp.json(),
                {
                    "PSQLCODE": "0",
                    "PCARNET_OUT": "20240001",
                    "PAPELLIDO1": "PEREZ",
                    "PAPELLIDO2": "LOPEZ",
                    "PNOMBRE1": "JUAN",
                    "PNOMBRE2": None,
                    "PCORRELATIVO": "12345",
                    "PCARRERA": "ISC",
                    "PMENSAJE": "OK",
                    "PAUTORIZA": "S",
                    "PMENSAJE_LAB": "Autorizado",
                },
            )

            invalid_resp = self.client.post(
                "/api/v1/lab/BuscarAlumno",
                json={"Usuario": "   ", "Carnet": ""},
            )
            self.assertEqual(invalid_resp.status_code, 200)
            self.assertEqual(invalid_resp.json(), {"Respuesta": "Parametros no válidos"})

            mock_pkg.carga_papel.return_value = {
                "RETORNO_FUNCION": "OK",
                "PSQLCODE": 0,
                "PMENSAJE": "Carga registrada",
            }
            papel_resp = self.client.post(
                "/api/v1/lab/CargaPapelLab",
                json={
                    "Usuario": "jdoe",
                    "Carrera": "ISC",
                    "Carnet": "20240001",
                    "Cantidad": 10,
                    "Monto": 5.5,
                    "Papel": "CARTA",
                },
            )
            self.assertEqual(papel_resp.status_code, 200)
            self.assertEqual(
                papel_resp.json(),
                {
                    "RETORNO_FUNCION": "OK",
                    "PSQLCODE": "0",
                    "PMENSAJE": "Carga registrada",
                },
            )

            papel_invalid = self.client.post(
                "/api/v1/lab/CargaPapelLab",
                json={
                    "Usuario": "jdoe",
                    "Carrera": "ISC",
                    "Carnet": "20240001",
                    "Cantidad": 0,
                    "Monto": 0,
                    "Papel": "CARTA",
                },
            )
            self.assertEqual(papel_invalid.status_code, 200)
            self.assertEqual(papel_invalid.json(), {"Respuesta": "Parametros no válidos"})

    def test_lab_cursor_endpoints_unwrap_retval(self):
        with patch.object(lab_router, "PkgLaboratorio") as mock_pkg_cls:
            mock_pkg = mock_pkg_cls.return_value

            mock_pkg.perfiles.return_value = {
                "PSQLCODE": "0",
                "RETVAL": [{"Depto": "TI", "Puesto": "Analista", "Status": "A"}],
            }
            for path in ("/api/v1/lab/BuscarPerfilesLab", "/api/v1/lab/BuscarPerfilesAgrupados"):
                resp = self.client.post(path, json={"Usuario": "jdoe", "Correlativo": "10"})
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json(), [{"Depto": "TI", "Puesto": "Analista", "Status": "A"}])

            mock_pkg.carreras_alumno.return_value = {
                "PSQLCODE": 0,
                "RETVAL": [
                    {
                        "Carrera": "ISC",
                        "Nombre": "Ingenieria",
                        "Nombre_Corto": "ISC",
                        "Nombre_Ingles": None,
                    }
                ],
            }
            carreras_resp = self.client.post(
                "/api/v1/lab/Alumnos/Carreras",
                json={"Usuario": "jdoe", "Carnet": "20240001"},
            )
            self.assertEqual(carreras_resp.status_code, 200)
            self.assertEqual(
                carreras_resp.json(),
                [
                    {
                        "Carrera": "ISC",
                        "Nombre": "Ingenieria",
                        "Nombre_Corto": "ISC",
                        "Nombre_Ingles": None,
                    }
                ],
            )

            mock_pkg.estado_cuenta_cp.return_value = {
                "PSQLCODE": 0,
                "RETVAL": [
                    {
                        "Saldo": "10.00",
                        "Carnet": "20240001",
                        "Carrera": "ISC",
                        "Cargos": "5.00",
                        "Concepto": "IMP",
                        "Descripcion": "Impresiones",
                    }
                ],
            }
            estado_resp = self.client.post(
                "/api/v1/lab/Alumnos/EstadoCuenta",
                json={"Usuario": "jdoe", "Carnet": "20240001", "Carrera": "ISC"},
            )
            self.assertEqual(estado_resp.status_code, 200)
            self.assertEqual(
                estado_resp.json(),
                [
                    {
                        "Saldo": "10.00",
                        "Carnet": "20240001",
                        "Carrera": "ISC",
                        "Cargos": "5.00",
                        "Concepto": "IMP",
                        "Descripcion": "Impresiones",
                    }
                ],
            )

            mock_pkg.laboratorio_pertenece.return_value = {
                "PSQLCODE": 0,
                "RETVAL": [
                    {"Rol": "ADMIN", "Codigorol": 1, "Lugar": 201, "Descripcion": "Lab 201"},
                    {"Rol": "ADMIN", "Codigorol": 1, "Lugar": 202, "Descripcion": None},
                ],
            }
            depto_resp = self.client.post("/api/v1/lab/Usuarios/Depto", json={"Usuario": "jdoe"})
            self.assertEqual(depto_resp.status_code, 200)
            self.assertEqual(
                depto_resp.json(),
                [
                    {"Rol": "ADMIN", "Codigorol": "1", "Lugar": "201", "Descripcion": "Lab 201"},
                    {"Rol": "ADMIN", "Codigorol": "1", "Lugar": "202", "Descripcion": None},
                ],
            )

            deptos_resp = self.client.post("/api/v1/lab/Usuarios/Deptos", json={"Usuario": "jdoe"})
            self.assertEqual(deptos_resp.status_code, 200)
            self.assertEqual(
                deptos_resp.json(),
                [
                    {
                        "Rol": "ADMIN",
                        "Codigorol": "1",
                        "Lugares": [
                            {"Rol": "ADMIN", "Codigorol": "1", "Lugar": "201", "Descripcion": "Lab 201"},
                            {"Rol": "ADMIN", "Codigorol": "1", "Lugar": "202", "Descripcion": None},
                        ],
                    }
                ],
            )

    def test_foto_http_contracts_including_base64_correlativo(self):
        raw = b"\xff\xd8\xff\xe0jpeg"
        b64_img = base64.b64encode(raw).decode("ascii")
        correlativo_b64 = base64.b64encode(b"12345").decode("ascii")
        correlativo_b64_unpadded = correlativo_b64.rstrip("=")

        with patch.object(foto_router, "FotografiaOracle") as mock_foto_cls:
            mock_foto_cls.return_value.get_foto_bytes.return_value = raw

            resp = self.client.get(f"/api/v1/foto/{correlativo_b64}")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers["content-type"], "application/octet-stream")
            self.assertEqual(resp.content, raw)

            resp_unpadded = self.client.get(f"/api/v1/foto/{correlativo_b64_unpadded}")
            self.assertEqual(resp_unpadded.status_code, 200)
            self.assertEqual(resp_unpadded.content, raw)

            bad_resp = self.client.get("/api/v1/foto/not_valid_base64!!!")
            self.assertEqual(bad_resp.status_code, 400)
            self.assertEqual(bad_resp.json(), {"detail": "Correlativo en base64 no válido"})

            mock_foto_cls.return_value.get_foto_bytes.return_value = None
            not_found_resp = self.client.get(f"/api/v1/foto/{correlativo_b64}")
            self.assertEqual(not_found_resp.status_code, 404)

            mock_foto_cls.return_value.get_foto_base64.return_value = b64_img
            b64_resp = self.client.get(f"/api/v1/fotob64/{correlativo_b64}")
            self.assertEqual(b64_resp.status_code, 200)
            self.assertEqual(
                b64_resp.json(),
                {"correlativo": 12345, "foto_base64": b64_img},
            )

            b64_unpadded_resp = self.client.get(f"/api/v1/fotob64/{correlativo_b64_unpadded}")
            self.assertEqual(b64_unpadded_resp.status_code, 200)
            self.assertEqual(
                b64_unpadded_resp.json(),
                {"correlativo": 12345, "foto_base64": b64_img},
            )

            b64_bad_resp = self.client.get("/api/v1/fotob64/not_valid_base64!!!")
            self.assertEqual(b64_bad_resp.status_code, 400)
            self.assertEqual(b64_bad_resp.json(), {"detail": "Correlativo en base64 no válido"})

        with patch.object(foto_router, "upload_photo") as mock_upload:
            mock_upload.return_value = foto_service.UploadPhotoResponse(
                actualizada=True,
                correlativo=12345,
                mensaje="Fotografía actualizada correctamente",
            )
            up_resp = self.client.post(
                "/api/v1/foto/SubirFoto",
                json={"CodigoEmpleado": "EMP10", "FotografiaB64": b64_img},
            )
            self.assertEqual(up_resp.status_code, 200)
            self.assertEqual(
                up_resp.json(),
                {
                    "actualizada": True,
                    "correlativo": 12345,
                    "mensaje": "Fotografía actualizada correctamente",
                },
            )

    def test_openapi_documents_all_lab_and_foto_responses(self):
        schema = self.client.get("/openapi.json").json()
        paths = schema["paths"]
        components = schema["components"]["schemas"]

        for model_name in (
            "ErrorResponse",
            "LabInvalidParamsResponse",
            "BuscarAlumnoResponse",
            "CargaPapelResponse",
            "PerfilLabItem",
            "CarreraAlumnoItem",
            "EstadoCuentaItem",
            "LaboratorioPerteneceItem",
            "LaboratorioAgrupadoItem",
            "PhotoBase64Response",
            "UploadPhotoResponse",
        ):
            self.assertIn(model_name, components)

        lab_paths = (
            "/api/v1/lab/BuscarAlumno",
            "/api/v1/lab/CargaPapelLab",
            "/api/v1/lab/BuscarPerfilesLab",
            "/api/v1/lab/BuscarPerfilesAgrupados",
            "/api/v1/lab/Alumnos/Carreras",
            "/api/v1/lab/Alumnos/EstadoCuenta",
            "/api/v1/lab/Usuarios/Depto",
            "/api/v1/lab/Usuarios/Deptos",
        )
        for path in lab_paths:
            op = paths[path]["post"]
            self.assertIn("200", op["responses"])
            self.assertIn("401", op["responses"])
            self.assertIn("500", op["responses"])
            schema_200 = op["responses"]["200"]["content"]["application/json"]["schema"]
            self.assertIn("anyOf", schema_200)

        foto_bytes_op = paths["/api/v1/foto/{correlativo}"]["get"]
        self.assertEqual(
            foto_bytes_op["responses"]["200"]["content"]["application/octet-stream"]["schema"],
            {"type": "string", "format": "binary"},
        )
        for code in ("400", "401", "404", "500"):
            self.assertIn(code, foto_bytes_op["responses"])

        foto_b64_op = paths["/api/v1/fotob64/{correlativo}"]["get"]
        for code in ("200", "400", "401", "404", "500"):
            self.assertIn(code, foto_b64_op["responses"])

        foto_upload_op = paths["/api/v1/foto/SubirFoto"]["post"]
        for code in ("200", "400", "401", "404", "500"):
            self.assertIn(code, foto_upload_op["responses"])


if __name__ == "__main__":
    unittest.main()

import base64
import logging
import oracledb
from typing import Any, List, Union

from oracleug.oracle_settings import OracleSettings

logger = logging.getLogger(__name__)


class ODBType:
    """Clase que define los tipos de datos de Oracle"""

    VARCHAR2 = "VARCHAR2"
    DECIMAL = "NUMBER"
    SYS_REFCURSOR = "CURSOR"
    PSQLCODE = "PSQLCODE"
    NUMBER = "NUMBER"
    DATE = "DATE"
    INT = "INTEGER"
    VARCHARLIST = "ARRAYVARCHAR2"
    BLOB = "BLOB"
    LONG_RAW = "LONG_RAW"
    RAW = "RAW"


class ODBDirection:
    """Clase que indica si el parametro es de salida, entrada o ambos"""
    IN = 'IN'
    OUT = 'OUT'
    INOUT = 'IN/OUT'


class ODBFunctionType:
    """Clase que define los tipos de funciones de Oracle"""

    NUMBER = "INT"
    STRING = "STRING"
    CURSOR = "CURSOR"


# Configuración de los tipos de retorno de las funciones Oracle.
_CURSOR_FN = {
    "cursor_type": oracledb.CURSOR,
    "retval_key": "RETORNO_FUNCION",
    "default_retval": [],
    "process_result": True,
}
_STRING_FN = {
    "cursor_type": oracledb.STRING,
    "retval_key": "RETORNO_FUNCION",
    "default_retval": None,
    "process_result": False,
}
_NUMBER_FN = {
    "cursor_type": oracledb.NUMBER,
    "retval_key": "RETORNO_FUNCION",
    "default_retval": None,
    "process_result": False,
}

_FUNCTION_TYPES = {
    ODBFunctionType.CURSOR: _CURSOR_FN,
    "SYS_REFCURSOR": _CURSOR_FN,
    ODBFunctionType.STRING: _STRING_FN,
    ODBFunctionType.NUMBER: _NUMBER_FN,
    "NUMBER": _NUMBER_FN,
}

ORACLE_TYPE_MAP = {
    ODBType.VARCHAR2: oracledb.DB_TYPE_VARCHAR,
    ODBType.NUMBER: oracledb.DB_TYPE_NUMBER,
    ODBType.DECIMAL: oracledb.DB_TYPE_NUMBER,
    ODBType.INT: oracledb.DB_TYPE_NUMBER,
    ODBType.DATE: oracledb.DB_TYPE_DATE,
    ODBType.SYS_REFCURSOR: oracledb.DB_TYPE_CURSOR,
    ODBType.BLOB: oracledb.DB_TYPE_BLOB,
    ODBType.RAW: oracledb.DB_TYPE_RAW,
    ODBType.LONG_RAW: oracledb.DB_TYPE_LONG_RAW,
}


def is_oracle_error(result: Any) -> bool:
    """Indica si una respuesta de Oracle corresponde a un error controlado (OOPS)."""
    return isinstance(result, dict) and any(
        str(key).upper() == "OOPS" for key in result
    )


class Oradb:
    """
    Clase que proporciona métodos para conectar y administrar una conexión a una base de datos Oracle.
    """

    def __init__(self):
        settings = OracleSettings()
        self.db_user = settings.db_user
        self.db_pass = settings.db_pass
        self.db_dns = settings.db_dns
        self.min_conns = settings.min_conns
        self.max_conns = settings.max_conns
        self.incr_conns = settings.incr_conns
        self.host = settings.db_host
        self.service = settings.db_name
        self.db_port = settings.db_port
        self.dsn = settings.db_dns
        self.pool = None
        self.connection = None
        self.transaction = False

    def convert_camel_case(self, texto: str) -> str:
        """Convierte una cadena en formato SNAKE_CASE a Nombre_Funcion."""
        palabras = texto.split("_")
        return "_".join(palabra.capitalize() for palabra in palabras)

    def normalize_oracle_response(self, value: Any) -> Any:
        """Normaliza recursivamente las llaves internas de registros provenientes de Oracle."""
        if isinstance(value, dict):
            return {
                self.convert_camel_case(str(key)) if isinstance(key, str) else key:
                self.normalize_oracle_response(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self.normalize_oracle_response(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.normalize_oracle_response(item) for item in value)
        return value

    def process_sys_refcursor(self, sys_refcursor) -> List[dict]:
        """Procesa un objeto SYS_REFCURSOR y devuelve una lista de diccionarios."""
        return self._read_rows(sys_refcursor)

    @staticmethod
    def _convert_value(value):
        """Convierte LOB a su contenido y bytes a base64."""
        if isinstance(value, oracledb.LOB):
            value = value.read()
        if isinstance(value, bytes):
            value = base64.b64encode(value).decode("utf-8")
        return value

    def _read_rows(self, cursor) -> List[dict]:
        """Lee las filas de un cursor y normaliza sus llaves a formato Nombre_Funcion."""
        if cursor is None or not cursor.description:
            return []
        header = [self.convert_camel_case(col[0]) for col in cursor.description]
        rows = [
            {header[i]: self._convert_value(row[i]) for i in range(len(header))}
            for row in cursor
        ]
        return self.normalize_oracle_response(rows)

    def _process_cursor(self, cursor_var) -> List[dict]:
        """Procesa una variable de cursor OUT y devuelve sus filas."""
        if cursor_var is None:
            return []
        value = cursor_var.getvalue()
        return self._read_rows(value)

    def _extract_out_params(self, params: List[dict], ora_param: dict) -> dict:
        """Extrae parámetros OUT/IN-OUT conservando las llaves externas en MAYÚSCULAS."""
        result = {}
        for param in params:
            if param["direccion"] not in ("OUT", "IN/OUT"):
                continue
            key = f'out_{param["nombre"].lower()}'
            out_name = str(param["nombre"]).upper()
            ora_type = ORACLE_TYPE_MAP.get(param["tipo"], param["tipo"])
            if ora_type == oracledb.DB_TYPE_CURSOR:
                result[out_name] = self._process_cursor(ora_param.get(key))
            elif key in ora_param:
                result[out_name] = self._convert_value(ora_param[key].getvalue())
        return result

    @staticmethod
    def _oracle_error(operation: str) -> dict:
        logger.exception("Error ejecutando operación Oracle: %s", operation)
        return {"OOPS": "Error interno consultando Oracle"}

    @staticmethod
    def _bind_params(cursor, params):
        """
        Crea las variables de cursor asociando los tipos nativos de oracledb
        en lugar de las cadenas de ODBType.
        """
        ora_param = {}
        send_param = []
        for param in params:
            direc = param["direccion"]
            nombre = param["nombre"].lower()
            raw_type = param["tipo"]

            # Mapeo a tipo nativo de oracledb
            ora_type = ORACLE_TYPE_MAP.get(raw_type, raw_type)

            if direc == "IN":
                key = f"in_{nombre}"
                var = cursor.var(ora_type)
                var.setvalue(0, param["valor"])
            elif direc == "OUT":
                key = f"out_{nombre}"
                var = cursor.var(ora_type)
            elif direc == "IN/OUT":
                key = f"out_{nombre}"
                var = cursor.var(ora_type)
                var.setvalue(0, param["valor"])
            else:
                continue
            ora_param[key] = var
            send_param.append(var)
        return send_param, ora_param

    @staticmethod
    def _process_query_params(cursor, params):
        """Procesa los parámetros para consultas dinámicas `execute`."""
        send_params = []
        dynamic_vars = []
        dynamic_var_names = []
        ora_psqlcode = {}

        for param in params:
            param_name = param["nombre"]
            param_value = param["valor"]
            param_type = param["tipo"]
            param_direction = param["direccion"]

            if param_type == ODBType.DATE:
                pass  # Mantiene el objeto datetime nativo
            elif param_type == ODBType.SYS_REFCURSOR:
                param_value = cursor.var(oracledb.CURSOR)
            elif param_type in [ODBType.INT, ODBType.DECIMAL, ODBType.NUMBER]:
                # Mantiene el valor numérico sin convertir a string para evitar ORA-06502
                param_value = param_value
            elif param_type == ODBType.VARCHAR2:
                param_value = str(param_value) if param_value is not None else None
            elif param_type == ODBType.VARCHARLIST:
                param_value = oracledb.Array(param_value, oracledb.STRING, 32767)
            elif param_type == ODBType.PSQLCODE:
                ora_psqlcode["PSQLCODE"] = cursor.var(oracledb.DB_TYPE_VARCHAR)
                ora_psqlcode["PSQLCODE"].setvalue(0, "0")
            elif param_type == ODBType.BLOB:
                if isinstance(param_value, str):
                    param_value = param_value.encode("utf-8")
            elif param_type in [ODBType.LONG_RAW, ODBType.RAW]:
                db_type = (
                    oracledb.DB_TYPE_LONG_RAW
                    if param_type == ODBType.LONG_RAW
                    else oracledb.DB_TYPE_RAW
                )
                if param_direction == "IN":
                    if isinstance(param_value, str):
                        param_value = param_value.encode("utf-8")
                    raw_var = cursor.var(db_type)
                    if param_value is not None:
                        raw_var.setvalue(0, param_value)
                    param_value = raw_var
                elif param_direction in ["OUT", "IN/OUT"]:
                    raw_var = cursor.var(db_type)
                    if param_direction == "IN/OUT" and param_value is not None:
                        if isinstance(param_value, str):
                            param_value = param_value.encode("utf-8")
                        raw_var.setvalue(0, param_value)
                    param_value = raw_var

            if param_direction == "IN":
                send_params.append(param_value)
            if param_direction in ["OUT", "IN/OUT"]:
                dynamic_var = (
                    ora_psqlcode["PSQLCODE"]
                    if param_type == ODBType.PSQLCODE
                    else param_value
                )
                send_params.append(dynamic_var)
                dynamic_vars.append(dynamic_var)
                dynamic_var_names.append(param_name)

        return send_params, dynamic_vars, dynamic_var_names

    def create_pool(self):
        """Crea un pool de conexiones Oracle."""
        try:
            self.pool = oracledb.create_pool(
                user=self.db_user,
                password=self.db_pass,
                dsn=self.db_dns,
                min=self.min_conns,
                max=self.max_conns,
                increment=self.incr_conns,
            )
        except oracledb.DatabaseError as e:
            raise ConnectionError("Error al crear el pool de conexiones: " + str(e))

    def close_connection(self):
        """Cierra la conexión activa."""
        if self.connection is not None:
            if self.transaction and self.pool is not None:
                self.pool.release(self.connection)
            else:
                self.connection.close()
            self.connection = None
            self.transaction = False

    def connect(self, transaction=False):
        """Establece una conexión."""
        try:
            if transaction:
                if self.pool is None:
                    self.create_pool()
                self.connection = self.pool.acquire()
            else:
                self.dsn = oracledb.makedsn(
                    self.host, self.db_port, service_name=self.service
                )
                self.connection = oracledb.connect(
                    user=self.db_user, password=self.db_pass, dsn=self.dsn
                )
            self.transaction = transaction
        except oracledb.DatabaseError as e:
            raise ConnectionError("Error al establecer la conexión: " + str(e))

    def commit(self):
        if self.connection is not None:
            self.connection.commit()

    def rollback(self):
        if self.connection is not None:
            self.connection.rollback()

    def begin_transaction(self):
        if self.connection is None:
            self.connect(transaction=True)
            self.connection.begin()

    def commit_transaction(self):
        if self.connection is not None:
            self.connection.commit()
            self.close_connection()

    def rollback_transaction(self):
        if self.connection is not None:
            self.connection.rollback()
            self.close_connection()

    def execute_procedure(
            self, procedure_name: str, params: List[dict]
    ) -> Union[dict, None]:
        """Ejecuta un procedimiento almacenado en Oracle."""
        try:
            if not self.transaction:
                self.connect()
            with self.connection.cursor() as cursor:
                send_param, ora_param = self._bind_params(cursor, params)
                cursor.callproc(procedure_name, send_param)
                return self._extract_out_params(params, ora_param)
        except (oracledb.DatabaseError, oracledb.InterfaceError):
            if not self.transaction and self.connection is not None:
                self.connection.rollback()
            return self._oracle_error(procedure_name)
        finally:
            if not self.transaction:
                self.commit()
                self.close_connection()

    def execute_function(
            self, function_name: str, params: List[dict], type_function: str
    ) -> Union[dict, None]:
        """Ejecuta una función en Oracle con los parámetros proporcionados."""
        config = _FUNCTION_TYPES.get(type_function)
        if config is None:
            raise ValueError(f"Tipo de función no soportado: {type_function}")

        try:
            if not self.transaction:
                self.connect()
            with self.connection.cursor() as cursor:
                send_param, ora_param = self._bind_params(cursor, params)
                retval = cursor.callfunc(
                    name=function_name,
                    return_type=config["cursor_type"],
                    parameters=send_param)
                result = self._extract_out_params(params, ora_param)

                if config["process_result"] and retval is not None:
                    cursor_results = self.process_sys_refcursor(retval)
                else:
                    cursor_results = (
                        config["default_retval"]
                        if retval is None
                        else self._convert_value(retval)
                    )
                return {
                    config["retval_key"].upper(): cursor_results,
                    **result
                }
        except (oracledb.DatabaseError, oracledb.InterfaceError):
            if not self.transaction and self.connection is not None:
                self.connection.rollback()
            return self._oracle_error(function_name)
        finally:
            if not self.transaction:
                self.commit()
                self.close_connection()

    def execute_query(self, query: str, params: List[dict]) -> Union[List[dict], None]:
        """Ejecuta una consulta SQL en Oracle."""
        try:
            if not self.transaction:
                self.connect()
            with self.connection.cursor() as cursor:
                send_params, dynamic_vars, dynamic_var_names = self._process_query_params(cursor, params)
                cursor.execute(query, send_params)

                if cursor.description:
                    return self._read_rows(cursor)

                if dynamic_vars:
                    out_results = {}
                    for name, var in zip(dynamic_var_names, dynamic_vars):
                        raw_value = var.getvalue()
                        if hasattr(raw_value, "description") and raw_value.description:
                            out_results[str(name).upper()] = self._read_rows(raw_value)
                        else:
                            out_results[str(name).upper()] = self._convert_value(raw_value)
                    return [out_results]

                return None
        except (oracledb.DatabaseError, oracledb.InterfaceError):
            if not self.transaction and self.connection is not None:
                self.connection.rollback()
            return self._oracle_error("consulta SQL")
        finally:
            if not self.transaction:
                self.commit()
                self.close_connection()

    def execute_query_with_transaction(
            self, query: str, params: List[dict]
    ) -> Union[List[dict], None]:
        """Ejecuta una consulta SQL en Oracle dentro de una transacción."""
        try:
            self.begin_transaction()

            with self.connection.cursor() as cursor:
                send_params, _, _ = self._process_query_params(cursor, params)
                cursor.execute(query, send_params)

                if cursor.description:
                    return self._read_rows(cursor)
                return None
        except (oracledb.DatabaseError, oracledb.InterfaceError):
            self.rollback_transaction()
            return self._oracle_error("consulta SQL transaccional")
        finally:
            self.commit_transaction()

    def check_health(self, timeout: float = 3.0) -> bool:
        """Verifica conectividad con Oracle ejecutando una consulta ligera con timeout acotado."""
        dsn = oracledb.makedsn(self.host, self.db_port, service_name=self.service)
        with oracledb.connect(
            user=self.db_user,
            password=self.db_pass,
            dsn=dsn,
            tcp_connect_timeout=timeout,
            retry_count=0,
        ) as connection:
            connection.call_timeout = int(timeout * 1000)
            with connection.cursor() as cursor:
                row = cursor.execute("SELECT 1 FROM DUAL").fetchone()
        return bool(row and row[0] == 1)

    def disconnect(self):
        """Cierra el pool de conexiones."""
        if self.pool is not None:
            self.pool.close()
            self.pool = None

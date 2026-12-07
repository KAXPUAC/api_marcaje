from oracleug.ora_db import Oradb, ODBType, ODBDirection, ODBFunctionType
from oracleug.utils.params import params


class PkgLaboratorio:
    def __init__(self, usuario: str = "API", ip: str = "0.0.0.0"):
        self.__usuario = usuario
        self.__ip = ip
        self.__con = Oradb()
        self.__types = ODBType()
        self.__direct = ODBDirection()
        self.__function = ODBFunctionType()

    def laboratorio_pertenece(self):
        parametros = [
            params("PUSUARIOAPLICACION", self.__usuario, self.__types.VARCHAR2, self.__direct.IN),
            params("PAPLICACION", "", self.__types.VARCHAR2, self.__direct.IN),
            params("PIP", self.__ip, self.__types.VARCHAR2, self.__direct.IN),
            params("PSQLCODE", "", self.__types.PSQLCODE, self.__direct.OUT),
            params("RETVAL", "", self.__types.SYS_REFCURSOR, self.__direct.OUT)
        ]
        name_procedure = "DBAFISICC.PKG_LABORATORIO.LABORATORIO_PERTENECE"
        return self.__con.execute_procedure(procedure_name=name_procedure, params=parametros)

    def perfiles(self, pcorrelativo: str):
        parametros = [
            params("PUSUARIOAPLICACION", self.__usuario, self.__types.VARCHAR2, self.__direct.IN),
            params("PAPLICACION", "", self.__types.VARCHAR2, self.__direct.IN),
            params("PIP", self.__ip, self.__types.VARCHAR2, self.__direct.IN),
            params("PSQLCODE", "", self.__types.PSQLCODE, self.__direct.OUT),
            params("PCORRELATIVO", pcorrelativo, self.__types.VARCHAR2, self.__direct.IN),
            params("RETVAL", "", self.__types.SYS_REFCURSOR, self.__direct.OUT)
        ]
        name_proc = "DBAFISICC.PKG_LABORATORIO.PERFILES"
        return self.__con.execute_procedure(procedure_name=name_proc, params=parametros)

    def buscar_alumno_lab(self, pcodigo_barras: str, pcarnet_in: str, pgraba_codigo: int, plaboratorio: int):
        parametros = [
            # Parametros Core
            params("PUSUARIOAPLICACION", self.__usuario, self.__types.VARCHAR2, self.__direct.IN),
            params("PAPLICACION", "", self.__types.VARCHAR2, self.__direct.IN),
            params("PIP", self.__ip, self.__types.VARCHAR2, self.__direct.IN),
            params("PSQLCODE", "", self.__types.PSQLCODE, self.__direct.OUT),
            # PARAMETROS APLICACION
            params("PCODIGO_BARRAS", pcodigo_barras, self.__types.VARCHAR2, self.__direct.IN),
            params("PCARNET_IN", pcarnet_in, self.__types.VARCHAR2, self.__direct.IN),
            params("PGRABA_CODIGO", pgraba_codigo, self.__types.NUMBER, self.__direct.IN),
            params("PLABORATORIO", plaboratorio, self.__types.NUMBER, self.__direct.IN),
            params("PCARNET_OUT", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PAPELLIDO1", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PAPELLIDO2", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PNOMBRE1", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PNOMBRE2", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PCORRELATIVO", "", self.__types.INT, self.__direct.OUT),
            params("PCARRERA", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PMENSAJE", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PAUTORIZA", "", self.__types.VARCHAR2, self.__direct.OUT),
            params("PMENSAJE_LAB", "", self.__types.VARCHAR2, self.__direct.OUT)
        ]
        nombre_sp = "DBAFISICC.PKG_LABORATORIO.BUSCAR_ALUMNO_LAB"
        return self.__con.execute_procedure(procedure_name=nombre_sp, params=parametros)

    def carga_papel(self, pcarrera: str, pcarnet: str, pcantidad: int, pmonto: float, ppapel: str):
        parametros = [
            # Parametros Core
            params("PUSUARIOAPLICACION", self.__usuario, self.__types.VARCHAR2, self.__direct.IN),
            params("PAPLICACION", "", self.__types.VARCHAR2, self.__direct.IN),
            params("PIP", self.__ip, self.__types.VARCHAR2, self.__direct.IN),
            params("PSQLCODE", "", self.__types.PSQLCODE, self.__direct.OUT),
            # PARAMETROS APLICACION
            params("PCARRERA", pcarrera, self.__types.VARCHAR2, self.__direct.IN),
            params("PCARNET", pcarnet, self.__types.VARCHAR2, self.__direct.IN),
            params("PCANTIDAD", pcantidad, self.__types.NUMBER, self.__direct.IN),
            params("PMONTO", pmonto, self.__types.NUMBER, self.__direct.IN),
            params("PPAPEL", ppapel, self.__types.VARCHAR2, self.__direct.IN),
            params("PMENSAJE", "", self.__types.VARCHAR2, self.__direct.OUT),
        ]
        name_procedure = "DBAFISICC.PKG_LABORATORIO.CARGA_PAPEL"
        return self.__con.execute_function(function_name=name_procedure, params=parametros,
                                           type_function=self.__function.STRING)

    def carreras_alumno(self, pcarnet: str):
        parametros = [
            # Parametros Core
            params("PUSUARIOAPLICACION", self.__usuario, self.__types.VARCHAR2, self.__direct.IN),
            params("PAPLICACION", "", self.__types.VARCHAR2, self.__direct.IN),
            params("PIP", self.__ip, self.__types.VARCHAR2, self.__direct.IN),
            params("PSQLCODE", "", self.__types.PSQLCODE, self.__direct.OUT),
            # PARAMETROS APLICACION
            params("PCARNET", pcarnet, self.__types.VARCHAR2, self.__direct.IN),
            params("RETVAL", "", self.__types.SYS_REFCURSOR, self.__direct.OUT)
        ]
        name_procedure = "DBAFISICC.PKG_LABORATORIO.CARRERAS_ALUMNO"
        return self.__con.execute_procedure(procedure_name=name_procedure, params=parametros)

    def estado_cuenta_cp(self, pcarnet: str, pcarrera: str):
        parametros = [
            # Parametros Core
            params("PUSUARIOAPLICACION", self.__usuario, self.__types.VARCHAR2, self.__direct.IN),
            params("PAPLICACION", "", self.__types.VARCHAR2, self.__direct.IN),
            params("PIP", self.__ip, self.__types.VARCHAR2, self.__direct.IN),
            params("PSQLCODE", "", self.__types.PSQLCODE, self.__direct.OUT),
            # PARAMETROS APLICACION
            params("PCARNET", pcarnet, self.__types.VARCHAR2, self.__direct.IN),
            params("PCARRERA", pcarrera, self.__types.VARCHAR2, self.__direct.IN),
            params("RETVAL", "", self.__types.SYS_REFCURSOR, self.__direct.OUT)
        ]
        name_procedure = "DBAFISICC.PKG_LABORATORIO.ESTADO_CUENTA_CP"
        return self.__con.execute_procedure(procedure_name=name_procedure, params=parametros)

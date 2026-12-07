from oracleug.ora_db import Oradb, ODBType, ODBDirection, ODBFunctionType
from oracleug.utils.params import params

types = ODBType()
direct = ODBDirection()


class PkgPersonal:
    def __init__(self, usuario: str = "API", aplicacion: str = "API", ip: str = "0.0.0.0"):
        self.__con = Oradb()
        self.__usuario = usuario
        self.__aplicacion = aplicacion
        self.__ip = ip
        self.__retval = params('RETVAL', '', types.SYS_REFCURSOR, direct.OUT)
        self.__sqlcode = params('PSQLCODE', '', types.NUMBER, direct.OUT)

    def ingreso_personal(self, pcodpers: str):
        parametros = [
            params('PCODPERS', pcodpers, types.VARCHAR2, direct.IN),
            params('PMENSAJE', '', types.VARCHAR2, direct.OUT),
            params('PAPLICACION', self.__aplicacion, types.VARCHAR2, direct.IN),
            params('PUSUARIOAPLICACION', self.__usuario, types.VARCHAR2, direct.IN),
            params('PIP', self.__ip, types.VARCHAR2, direct.IN),
            self.__sqlcode
        ]
        nombre_procedure = "DBAFISICC.PKG_PERSONAL.INGRESO_PERSONAL"
        return self.__con.execute_function(nombre_procedure, parametros, type_function=ODBFunctionType.STRING)

    def ingreso_docente(self, pcodpers: str, maquina: str, lab: str):
        parametros = [
            params('PCODPERS', pcodpers, types.VARCHAR2, direct.IN),
            params('PMAQUINA', maquina, types.VARCHAR2, direct.IN),
            params('PLUGAR', lab, types.NUMBER, direct.IN),
            params('PUSUARIO', self.__usuario, types.VARCHAR2, direct.IN),
        ]
        nombre_procedure = "DBAFISICC.PKG_PERSONAL.INGRESO_DOCENTE"
        return self.__con.execute_function(nombre_procedure, parametros, type_function=ODBFunctionType.STRING)

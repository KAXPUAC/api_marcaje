import base64

from oracleug.ora_db import ODBDirection, ODBType, Oradb, is_oracle_error


class FotografiaOracle:
    """Consultas y actualizaciones de fotografía sobre DBAFISICC.CACARNETBITB."""

    __foto_por_correlativo = """
                SELECT FOTO
                FROM DBAFISICC.CACARNETBITB
                WHERE CORRELATIVO = :1
                """

    __actualizar_foto = """
                UPDATE DBAFISICC.CACARNETBITB
                SET FOTO = :1
                WHERE CORRELATIVO = :2
                """

    def __init__(self):
        self.__con = Oradb()

    def get_foto_bytes(self, correlativo: int) -> bytes | None:
        """Obtiene la foto LONG RAW asociada al correlativo como bytes."""
        parametros = [{
            "nombre": "correlativo",
            "valor": int(correlativo),
            "tipo": ODBType.INT,
            "direccion": ODBDirection.IN,
        }]
        resultado = self.__con.execute_query(
            query=self.__foto_por_correlativo,
            params=parametros,
        )

        if is_oracle_error(resultado):
            raise RuntimeError("Error consultando la foto del usuario")

        if not isinstance(resultado, list) or not resultado:
            return None

        foto = resultado[0].get("Foto")
        if foto is None:
            return None
        if isinstance(foto, bytes):
            return foto
        if isinstance(foto, str):
            return base64.b64decode(foto)
        raise TypeError("El campo FOTO no contiene un valor binario válido")

    def get_foto_base64(self, correlativo: int) -> str | None:
        """Obtiene la foto LONG RAW asociada al correlativo codificada en base64."""
        foto = self.get_foto_bytes(correlativo)
        return base64.b64encode(foto).decode("ascii") if foto else None

    def grabar_foto(self, foto: bytes, correlativo: int) -> None:
        """Actualiza la foto LONG RAW asociada al correlativo en Oracle."""
        parametros = [
            {
                "nombre": "foto",
                "valor": foto,
                "tipo": ODBType.LONG_RAW,
                "direccion": ODBDirection.IN,
            },
            {
                "nombre": "correlativo",
                "valor": int(correlativo),
                "tipo": ODBType.INT,
                "direccion": ODBDirection.IN,
            },
        ]
        resultado = self.__con.execute_query(
            query=self.__actualizar_foto,
            params=parametros,
        )
        if is_oracle_error(resultado):
            raise RuntimeError("Error grabando la foto del usuario en Oracle")

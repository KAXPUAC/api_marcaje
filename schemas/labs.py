from pydantic import BaseModel, ConfigDict, Field


class BuscarPerfiles(BaseModel):
    Usuario: str
    Correlativo: str


class CarrerasAlumnos(BaseModel):
    Usuario: str
    Carnet: str


class EstadoCuenta(CarrerasAlumnos):
    Carrera: str


class ObtenerLab(BaseModel):
    Usuario: str


class BuscarAlumno(BaseModel):
    Usuario: str
    CodigoBarras: str = ""
    Carnet: str = ""
    GrabaCodigo: int = 0
    Laboratorio: int = 0


class CargaPapel(BaseModel):
    Usuario: str
    Carrera: str
    Carnet: str
    Cantidad: int
    Monto: float
    Papel: str


class LabInvalidParamsResponse(BaseModel):
    """Respuesta devuelta cuando faltan parámetros requeridos en /lab."""

    model_config = ConfigDict(extra="forbid")

    Respuesta: str = Field(description="Mensaje indicando que los parámetros no son válidos")


class BuscarAlumnoResponse(BaseModel):
    """Parámetros OUT de DBAFISICC.PKG_LABORATORIO.BUSCAR_ALUMNO_LAB."""

    model_config = ConfigDict(extra="forbid")

    PSQLCODE: str | None = None
    PCARNET_OUT: str | None = None
    PAPELLIDO1: str | None = None
    PAPELLIDO2: str | None = None
    PNOMBRE1: str | None = None
    PNOMBRE2: str | None = None
    PCORRELATIVO: str | None = None
    PCARRERA: str | None = None
    PMENSAJE: str | None = None
    PAUTORIZA: str | None = None
    PMENSAJE_LAB: str | None = None


class CargaPapelResponse(BaseModel):
    """Retorno y parámetros OUT de DBAFISICC.PKG_LABORATORIO.CARGA_PAPEL."""

    model_config = ConfigDict(extra="forbid")

    RETORNO_FUNCION: str | None = None
    PSQLCODE: str | None = None
    PMENSAJE: str | None = None


class PerfilLabItem(BaseModel):
    """Registro devuelto por el cursor de DBAFISICC.PKG_LABORATORIO.PERFILES."""

    Depto: str | None = None
    Puesto: str | None = None
    Status: str | None = None


class CarreraAlumnoItem(BaseModel):
    """Registro devuelto por el cursor de DBAFISICC.PKG_LABORATORIO.CARRERAS_ALUMNO."""

    Carrera: str | None = None
    Nombre: str | None = None
    Nombre_Corto: str | None = None
    Nombre_Ingles: str | None = None


class EstadoCuentaItem(BaseModel):
    """Registro devuelto por el cursor de DBAFISICC.PKG_LABORATORIO.ESTADO_CUENTA_CP."""

    Saldo: str | None = None
    Carnet: str
    Carrera: str
    Cargos: str | None = None
    Concepto: str | None = None
    Descripcion: str | None = None


class LaboratorioPerteneceItem(BaseModel):
    """Registro devuelto por el cursor de DBAFISICC.PKG_LABORATORIO.LABORATORIO_PERTENECE."""

    Rol: str
    Codigorol: str
    Lugar: str
    Descripcion: str | None = None


class LaboratorioAgrupadoItem(BaseModel):
    """Laboratorios pertenecientes al usuario agrupados por rol."""

    Rol: str
    Codigorol: str
    Lugares: list[LaboratorioPerteneceItem]

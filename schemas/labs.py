from pydantic import BaseModel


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

from pydantic import BaseModel


class PhotoBase64Response(BaseModel):
    correlativo: int
    foto_base64: str


class Fotografia(BaseModel):
    CodigoEmpleado: str
    FotografiaB64: str


class UploadPhotoResponse(BaseModel):
    actualizada: bool
    correlativo: int
    mensaje: str

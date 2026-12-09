from pydantic import BaseModel, Field


class PhotoBase64Response(BaseModel):
    correlativo: int = Field(description="Correlativo de la persona")
    foto_base64: str = Field(description="Fotografía codificada en base64")


class Fotografia(BaseModel):
    CodigoEmpleado: str
    FotografiaB64: str


class UploadPhotoResponse(BaseModel):
    actualizada: bool = Field(description="Indica si la fotografía fue modificada en Oracle")
    correlativo: int = Field(description="Correlativo asociado al código de empleado")
    mensaje: str = Field(description="Mensaje descriptivo del resultado de la operación")

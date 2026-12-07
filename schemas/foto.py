from pydantic import BaseModel


class PhotoBase64Response(BaseModel):
    correlativo: int
    foto_base64: str

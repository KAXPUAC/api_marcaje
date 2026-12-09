from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    detail: str = Field(description="Detalle del error devuelto por la API")

from oracleug.scripts.empleados import Empleados
from services.auth_service import get_current_user

from schemas.people import (
    PhotoBase64Response,
)
from fastapi import APIRouter, Depends, HTTPException, Response
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/foto", tags=["Fotografía"])


@router.get(
    "/{correlativo}",
    response_class=Response,
    summary="Obtener foto como bytes",
)
def get_photo_bytes(
        correlativo: int,
        current_user: dict = Depends(get_current_user),
):
    """Devuelve la foto LONG RAW asociada al correlativo."""
    try:
        foto = Empleados().get_foto_bytes(correlativo)
        if foto is None:
            raise HTTPException(status_code=404, detail="Foto no encontrada")
        return Response(content=foto, media_type="application/octet-stream")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error obteniendo la foto del correlativo %s", correlativo)
        raise HTTPException(status_code=500, detail="Error obteniendo la foto") from exc


@router.get(
    "b64/{correlativo}",
    response_model=PhotoBase64Response,
    summary="Obtener foto como base64",
)
def get_photo_base64(
        correlativo: int,
        current_user: dict = Depends(get_current_user),
) -> PhotoBase64Response:
    """Devuelve la foto LONG RAW asociada al correlativo en base64."""
    try:
        foto = Empleados().get_foto_base64(correlativo)
        if foto is None:
            raise HTTPException(status_code=404, detail="Foto no encontrada")
        return PhotoBase64Response(
            correlativo=correlativo,
            foto_base64=foto,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error obteniendo la foto base64 del correlativo %s", correlativo)
        raise HTTPException(status_code=500, detail="Error obteniendo la foto") from exc

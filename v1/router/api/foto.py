import logging

from fastapi import APIRouter, Depends, HTTPException, Response

from oracleug.scripts.fotografia import FotografiaOracle
from schemas.foto import Fotografia, PhotoBase64Response, UploadPhotoResponse
from services.auth_service import get_current_user
from services.foto_service import upload_photo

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
        foto = FotografiaOracle().get_foto_bytes(correlativo)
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
        foto = FotografiaOracle().get_foto_base64(correlativo)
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


@router.post(
    "/SubirFoto",
    response_model=UploadPhotoResponse,
    summary="Subir o actualizar fotografía en Oracle",
)
def subir_fotografia(
    foto: Fotografia,
    current_user: dict = Depends(get_current_user),
) -> UploadPhotoResponse:
    """Actualiza la fotografía LONG RAW en Oracle a partir del código de empleado."""
    try:
        return upload_photo(
            codigo_empleado=foto.CodigoEmpleado,
            fotografia_b64=foto.FotografiaB64,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "Error subiendo la fotografía para el código %s",
            foto.CodigoEmpleado,
        )
        raise HTTPException(
            status_code=500,
            detail="Error actualizando la fotografía",
        ) from exc

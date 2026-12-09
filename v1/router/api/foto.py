import base64
import binascii
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from oracleug.scripts.fotografia import FotografiaOracle
from schemas.common import ErrorResponse
from schemas.foto import Fotografia, PhotoBase64Response, UploadPhotoResponse
from services.auth_service import get_current_user
from services.foto_service import upload_photo

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/foto", tags=["Fotografía"])


def _decode_correlativo_base64(correlativo: str) -> int:
    """Decodifica un correlativo enviado en base64 (estándar o URL-safe) a entero positivo."""
    raw = (correlativo or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Correlativo en base64 no válido")
    normalized = raw.replace("-", "+").replace("_", "/")
    padded = normalized + "=" * (-len(normalized) % 4)
    try:
        decoded_bytes = base64.b64decode(padded.encode("ascii"), validate=True)
        correlativo_int = int(decoded_bytes.decode("utf-8").strip())
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Correlativo en base64 no válido",
        ) from exc
    if correlativo_int <= 0:
        raise HTTPException(
            status_code=400,
            detail="Correlativo en base64 no válido",
        )
    return correlativo_int


@router.get(
    "/{correlativo}",
    response_class=Response,
    summary="Obtener foto como bytes",
    responses={
        200: {
            "description": "Fotografía en formato binario",
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        },
        400: {"model": ErrorResponse, "description": "Correlativo en base64 no válido"},
        401: {"model": ErrorResponse, "description": "No autenticado"},
        404: {"model": ErrorResponse, "description": "Foto no encontrada"},
        500: {"model": ErrorResponse, "description": "Error obteniendo la foto"},
    },
)
def get_photo_bytes(
    correlativo: Annotated[str, Path(description="Correlativo codificado en base64")],
    current_user: dict = Depends(get_current_user),
) -> Response:
    """Devuelve la foto LONG RAW asociada al correlativo enviado en base64."""
    try:
        correlativo_int = _decode_correlativo_base64(correlativo)
        foto = FotografiaOracle().get_foto_bytes(correlativo=correlativo_int)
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
    responses={
        400: {"model": ErrorResponse, "description": "Correlativo en base64 no válido"},
        401: {"model": ErrorResponse, "description": "No autenticado"},
        404: {"model": ErrorResponse, "description": "Foto no encontrada"},
        500: {"model": ErrorResponse, "description": "Error obteniendo la foto"},
    },
)
def get_photo_base64(
    correlativo: Annotated[str, Path(description="Correlativo codificado en base64")],
    current_user: dict = Depends(get_current_user),
) -> PhotoBase64Response:
    """Devuelve la foto LONG RAW asociada al correlativo enviado en base64."""
    try:
        correlativo_int = _decode_correlativo_base64(correlativo)
        foto = FotografiaOracle().get_foto_base64(correlativo_int)
        if foto is None:
            raise HTTPException(status_code=404, detail="Foto no encontrada")
        return PhotoBase64Response(
            correlativo=correlativo_int,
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
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Datos de fotografía o código de empleado inválidos",
        },
        401: {"model": ErrorResponse, "description": "No autenticado"},
        404: {
            "model": ErrorResponse,
            "description": "Correlativo o registro de fotografía no encontrado",
        },
        500: {"model": ErrorResponse, "description": "Error actualizando la fotografía"},
    },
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

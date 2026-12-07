import base64
import binascii

from fastapi import HTTPException

from oracleug.models.pkg_ci import PkgCi
from oracleug.ora_db import is_oracle_error
from oracleug.scripts.fotografia import FotografiaOracle
from schemas.foto import UploadPhotoResponse


def decode_base64_image(fotografia_b64: str) -> bytes:
    """Limpia y decodifica una imagen en base64 (acepta prefijo data URI)."""
    raw = (fotografia_b64 or "").strip()
    if not raw:
        raise HTTPException(
            status_code=400,
            detail="La fotografía en base64 es obligatoria",
        )
    if raw.lower().startswith("data:") and "," in raw:
        raw = raw.split(",", 1)[1]
    cleaned = "".join(raw.split())
    try:
        image_bytes = base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="La fotografía en base64 no tiene un formato válido",
        ) from exc

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="La fotografía está vacía",
        )
    return image_bytes


def upload_photo(codigo_empleado: str, fotografia_b64: str) -> UploadPhotoResponse:
    """Valida, decodifica y actualiza la fotografía LONG RAW en Oracle."""
    codigo = (codigo_empleado or "").strip()
    if not codigo:
        raise HTTPException(
            status_code=400,
            detail="El código de empleado es obligatorio",
        )

    foto_bytes = decode_base64_image(fotografia_b64)

    correlativo_res = PkgCi().correlativo(codigo)
    if is_oracle_error(correlativo_res):
        raise HTTPException(
            status_code=500,
            detail="Error consultando el correlativo en Oracle",
        )

    raw_correlativo = (
        correlativo_res.get("RETORNO_FUNCION")
        if isinstance(correlativo_res, dict)
        else None
    )
    try:
        correlativo = int(raw_correlativo) if raw_correlativo is not None else 0
    except (TypeError, ValueError):
        correlativo = 0

    if correlativo <= 0:
        raise HTTPException(
            status_code=404,
            detail="No se encontró un correlativo asociado al código proporcionado",
        )

    fotografia_db = FotografiaOracle()
    foto_anterior = fotografia_db.get_foto_bytes(correlativo)
    if foto_anterior == foto_bytes:
        return UploadPhotoResponse(
            actualizada=False,
            correlativo=correlativo,
            mensaje="La fotografía enviada es idéntica a la registrada",
        )

    fotografia_db.grabar_foto(foto_bytes, correlativo)
    foto_actual = fotografia_db.get_foto_bytes(correlativo)

    if foto_actual is None:
        raise HTTPException(
            status_code=404,
            detail="No existe registro de fotografía para el correlativo indicado",
        )

    if foto_actual != foto_bytes:
        return UploadPhotoResponse(
            actualizada=False,
            correlativo=correlativo,
            mensaje="No se pudo confirmar el cambio de la fotografía en Oracle",
        )

    return UploadPhotoResponse(
        actualizada=True,
        correlativo=correlativo,
        mensaje="Fotografía actualizada correctamente",
    )

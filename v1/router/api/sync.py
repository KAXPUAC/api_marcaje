from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException
from oracleug.models.dynamics import Dynamics
from oracleug.ora_db import is_oracle_error
from services.rekognition_service import RekognitionService
from aws.aws_settings import aws_settings
from services.sync_service import SyncService
from services.auth_service import get_current_user
from fastapi import Depends
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sync", tags=["Sincronización"])


@router.post("/departamento/{coddepa}/")
def sync_departamento(coddepa: str, current_user: dict = Depends(get_current_user)):
    """Sincroniza un departamento."""
    try:
        return SyncService.sincronizar_departamento(coddepa)
    except Exception as e:
        message = f"Error al verificar estado del departamento {coddepa}: {e}"
        logger.error(message)
        raise HTTPException(status_code=500, detail=str(message))


@router.post("/departamento/{coddepa}/status/")
def status_departamento(coddepa: str, current_user: dict = Depends(get_current_user)):
    """Verifica si la collection existe y cuántas caras tiene."""

    collection_id = RekognitionService.obtener_nombre_coleccion(coddepa)
    try:
        desc = aws_settings.rekognition().describe_collection(CollectionId=collection_id)
        return {
            "Coleccion": collection_id,
            "Cantidad Rostros": desc.get('FaceCount', 0),
            "Creado": str(desc.get('CreationTimestamp'))
        }
    except ClientError as e:
        if e.response['Error']['Code'] == 'ResourceNotFoundException':
            return {"collection_id": collection_id, "face_count": 0, "exists": False}
        raise



@router.delete("/departamento/{coddepa}/")
def eliminar_coleccion_departamento(
        coddepa: str,
        current_user: dict = Depends(get_current_user),
):
    """Elimina la colección de Rekognition de un departamento."""
    collection_id = RekognitionService.obtener_nombre_coleccion(coddepa)

    try:
        response = RekognitionService.eliminar_coleccion(coddepa)
        return {
            "message": "Colección eliminada correctamente",
            "collection_id": collection_id,
            "status_code": response.get("StatusCode"),
        }
    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code")
        if error_code == "ResourceNotFoundException":
            raise HTTPException(
                status_code=404,
                detail=f"La colección {collection_id} no existe",
            ) from e

        logger.exception("Error al eliminar la colección %s", collection_id)
        raise HTTPException(
            status_code=502,
            detail=f"Error al eliminar la colección {collection_id}",
        ) from e


@router.get("/departamentos")
def get_departamentos(current_user: dict = Depends(get_current_user)):
    """Obtiene la lista de departamentos de Oracle"""
    try:
        dynamics = Dynamics()
        deptos = dynamics.obtener_departamentos()
        if is_oracle_error(deptos):
            raise HTTPException(
                status_code=500,
                detail="Error consultando los departamentos en Oracle",
            )
        if isinstance(deptos, dict) and isinstance(deptos.get("RETVAL"), list):
            return deptos["RETVAL"]
        message = "No se obtuvo la lista de departamentos"
        logger.error(message)
        raise HTTPException(status_code=500, detail=message)
    except HTTPException:
        raise
    except Exception as e:
        message = f"Error al obtener departamentos: {e}"
        raise HTTPException(status_code=500, detail=str(message))

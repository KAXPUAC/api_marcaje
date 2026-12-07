from botocore.exceptions import ClientError
from fastapi import APIRouter, Request, HTTPException
from oracleug.models.dynamics import Dynamics
from services.rekognition_service import RekognitionService
from aws.aws_settings import aws_settings
from services.sync_service import SyncService
from services.auth_service import get_current_user
from starlette.responses import JSONResponse
from utils.utils import force_strings, group_labs
from fastapi import Depends
from schemas.labs import CarrerasAlumnos, EstadoCuenta, ObtenerLab, BuscarAlumno, CargaPapel, BuscarPerfiles
from oracleug.models.pkg_laboratorio import PkgLaboratorio
from oracleug.ora_db import is_oracle_error
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/lab", tags=["Laboratorio"])


@router.post("/BuscarAlumno")
def buscar_alumno(request: Request, data: BuscarAlumno, current_user: dict = Depends(get_current_user)):
    usuario = data.Usuario.strip()
    codigo_barras = data.CodigoBarras.strip()
    carnet = data.Carnet.strip()

    if usuario and (codigo_barras or carnet):
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)

        result = pkg.buscar_alumno_lab(pcodigo_barras=codigo_barras, pcarnet_in=carnet, pgraba_codigo=data.GrabaCodigo,
                                       plaboratorio=data.Laboratorio)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando las carreras del alumno",
            )
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post("/CargaPapelLab")
def carga_papel(request: Request, info: CargaPapel, current_user: dict = Depends(get_current_user)):
    usuario = info.Usuario.strip()
    carrera = info.Carrera.strip()
    carnet = info.Carnet.strip()
    if usuario and carrera and carnet and info.Cantidad != 0 and info.Monto != 0:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.carga_papel(pcarrera=carrera, pcarnet=carnet, pcantidad=info.Cantidad, pmonto=info.Monto,
                                 ppapel=info.Papel)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando las carreras del alumno",
            )
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post("/BuscarPerfilesLab")
def buscar_perfiles(request: Request, data: BuscarPerfiles, current_user: dict = Depends(get_current_user)):
    usuario = data.Usuario.strip()
    correlativo = data.Correlativo.strip()

    if usuario and correlativo:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.perfiles(pcorrelativo=correlativo)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando las carreras del alumno",
            )
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post("/BuscarPerfilesAgrupados")
def perfiles(request: Request, data: BuscarPerfiles, current_user: dict = Depends(get_current_user)):
    usuario = data.Usuario.strip()
    correlativo = data.Correlativo.strip()
    if usuario and correlativo:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.perfiles(pcorrelativo=correlativo)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando las carreras del alumno",
            )
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post("/Alumnos/Carreras")
def carreras_alumno(request: Request, info: CarrerasAlumnos, current_user: dict = Depends(get_current_user)):
    carnet = info.Carnet.strip()
    usuario = info.Usuario.strip()
    if carnet and usuario:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.carreras_alumno(pcarnet=carnet)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando las carreras del alumno",
            )
        return force_strings(result)
    else:
        return {"Respuesta": "Parámetros no válidos"}


@router.post("/Alumnos/EstadoCuenta")
def estado_cuenta(request: Request, info: EstadoCuenta, current_user: dict = Depends(get_current_user)):
    carnet = info.Carnet.strip()
    usuario = info.Usuario.strip()
    carrera = info.Carrera.strip()

    if carnet and usuario and carrera:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.estado_cuenta_cp(pcarnet=carnet, pcarrera=carrera)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando las carreras del alumno",
            )
        return force_strings(result)
    else:
        return {"Respuesta": "Parámetros no válidos"}


@router.post("/Usuarios/Depto")
def obtener_lab(request: Request, info: ObtenerLab, current_user: dict = Depends(get_current_user)):
    usuario = info.Usuario.strip()

    if usuario:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.laboratorio_pertenece()
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando el departamento del usuario",
            )
        return force_strings(result)
    else:
        return {"Respuesta": "Parametros no válidos"}


@router.post("/Usuarios/Deptos")
def obtener_labs(request: Request, info: ObtenerLab, current_user: dict = Depends(get_current_user)):
    usuario = info.Usuario.strip()
    if usuario:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.laboratorio_pertenece()
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando el departamento del usuario",
            )
        if 'RETVAL' in result:
            retval = result['RETVAL']
            retval = group_labs(retval) if (len(retval) > 0) else []
            result['RETVAL'] = retval
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from oracleug.models.pkg_laboratorio import PkgLaboratorio
from oracleug.ora_db import is_oracle_error
from schemas.common import ErrorResponse
from schemas.labs import (
    BuscarAlumno,
    BuscarAlumnoResponse,
    BuscarPerfiles,
    CargaPapel,
    CargaPapelResponse,
    CarreraAlumnoItem,
    CarrerasAlumnos,
    EstadoCuenta,
    EstadoCuentaItem,
    LabInvalidParamsResponse,
    LaboratorioAgrupadoItem,
    LaboratorioPerteneceItem,
    ObtenerLab,
    PerfilLabItem,
)
from services.auth_service import get_current_user
from utils.utils import force_strings, group_labs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/lab", tags=["Laboratorio"])


def _extract_retval(result: Any) -> list[dict[str, Any]]:
    """Extrae la lista de registros desde RETVAL validando PSQLCODE."""
    if isinstance(result, dict):
        psqlcode = result.get("PSQLCODE")
        if psqlcode is not None and str(psqlcode).strip() not in ("", "0"):
            return []
        retval = result.get("RETVAL")
        if isinstance(retval, list):
            return retval
    if isinstance(result, list):
        return result
    return []


def _lab_error_responses(detail_500: str) -> dict[int | str, dict[str, Any]]:
    return {
        401: {"model": ErrorResponse, "description": "No autenticado"},
        500: {"model": ErrorResponse, "description": detail_500},
    }


@router.post(
    "/BuscarAlumno",
    response_model=BuscarAlumnoResponse | LabInvalidParamsResponse,
    summary="Buscar alumno en laboratorio",
    responses=_lab_error_responses("Error buscando al alumno en laboratorio"),
)
def buscar_alumno(
    request: Request,
    data: BuscarAlumno,
    current_user: dict = Depends(get_current_user),
):
    usuario = data.Usuario.strip()
    codigo_barras = data.CodigoBarras.strip()
    carnet = data.Carnet.strip()

    if usuario and (codigo_barras or carnet):
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)

        result = pkg.buscar_alumno_lab(
            pcodigo_barras=codigo_barras,
            pcarnet_in=carnet,
            pgraba_codigo=data.GrabaCodigo,
            plaboratorio=data.Laboratorio,
        )
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error buscando al alumno en laboratorio",
            )
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post(
    "/CargaPapelLab",
    response_model=CargaPapelResponse | LabInvalidParamsResponse,
    summary="Registrar carga de papel en laboratorio",
    responses=_lab_error_responses("Error registrando la carga de papel"),
)
def carga_papel(
    request: Request,
    info: CargaPapel,
    current_user: dict = Depends(get_current_user),
):
    usuario = info.Usuario.strip()
    carrera = info.Carrera.strip()
    carnet = info.Carnet.strip()
    if usuario and carrera and carnet and info.Cantidad != 0 and info.Monto != 0:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.carga_papel(
            pcarrera=carrera,
            pcarnet=carnet,
            pcantidad=info.Cantidad,
            pmonto=info.Monto,
            ppapel=info.Papel,
        )
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error registrando la carga de papel",
            )
        return force_strings(result)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post(
    "/BuscarPerfilesLab",
    response_model=list[PerfilLabItem] | LabInvalidParamsResponse,
    summary="Buscar perfiles de laboratorio",
    responses=_lab_error_responses("Error consultando los perfiles del usuario"),
)
def buscar_perfiles(
    request: Request,
    data: BuscarPerfiles,
    current_user: dict = Depends(get_current_user),
):
    usuario = data.Usuario.strip()
    correlativo = data.Correlativo.strip()

    if usuario and correlativo:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.perfiles(pcorrelativo=correlativo)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando los perfiles del usuario",
            )
        return force_strings(_extract_retval(result))
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post(
    "/BuscarPerfilesAgrupados",
    response_model=list[PerfilLabItem] | LabInvalidParamsResponse,
    summary="Buscar perfiles agrupados de laboratorio",
    responses=_lab_error_responses("Error consultando los perfiles del usuario"),
)
def perfiles(
    request: Request,
    data: BuscarPerfiles,
    current_user: dict = Depends(get_current_user),
):
    usuario = data.Usuario.strip()
    correlativo = data.Correlativo.strip()
    if usuario and correlativo:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.perfiles(pcorrelativo=correlativo)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando los perfiles del usuario",
            )
        return force_strings(_extract_retval(result))
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }


@router.post(
    "/Alumnos/Carreras",
    response_model=list[CarreraAlumnoItem] | LabInvalidParamsResponse,
    summary="Consultar carreras del alumno",
    responses=_lab_error_responses("Error consultando las carreras del alumno"),
)
def carreras_alumno(
    request: Request,
    info: CarrerasAlumnos,
    current_user: dict = Depends(get_current_user),
):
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
        return force_strings(_extract_retval(result))
    else:
        return {"Respuesta": "Parámetros no válidos"}


@router.post(
    "/Alumnos/EstadoCuenta",
    response_model=list[EstadoCuentaItem] | LabInvalidParamsResponse,
    summary="Consultar estado de cuenta del alumno",
    responses=_lab_error_responses("Error consultando el estado de cuenta del alumno"),
)
def estado_cuenta(
    request: Request,
    info: EstadoCuenta,
    current_user: dict = Depends(get_current_user),
):
    carnet = info.Carnet.strip()
    usuario = info.Usuario.strip()
    carrera = info.Carrera.strip()

    if carnet and usuario and carrera:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.estado_cuenta_cp(pcarnet=carnet, pcarrera=carrera)
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando el estado de cuenta del alumno",
            )
        return force_strings(_extract_retval(result))
    else:
        return {"Respuesta": "Parámetros no válidos"}


@router.post(
    "/Usuarios/Depto",
    response_model=list[LaboratorioPerteneceItem] | LabInvalidParamsResponse,
    summary="Consultar laboratorios del usuario",
    responses=_lab_error_responses("Error consultando el departamento del usuario"),
)
def obtener_lab(
    request: Request,
    info: ObtenerLab,
    current_user: dict = Depends(get_current_user),
):
    usuario = info.Usuario.strip()

    if usuario:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.laboratorio_pertenece()
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando el departamento del usuario",
            )
        return force_strings(_extract_retval(result))
    else:
        return {"Respuesta": "Parametros no válidos"}


@router.post(
    "/Usuarios/Deptos",
    response_model=list[LaboratorioAgrupadoItem] | LabInvalidParamsResponse,
    summary="Consultar laboratorios agrupados del usuario",
    responses=_lab_error_responses("Error consultando los departamentos del usuario"),
)
def obtener_labs(
    request: Request,
    info: ObtenerLab,
    current_user: dict = Depends(get_current_user),
):
    usuario = info.Usuario.strip()
    if usuario:
        pkg = PkgLaboratorio(usuario=usuario, ip=request.state.client_ip)
        result = pkg.laboratorio_pertenece()
        if is_oracle_error(result):
            raise HTTPException(
                status_code=500,
                detail="Error consultando los departamentos del usuario",
            )
        retval = _extract_retval(result)
        grouped = group_labs(retval) if retval else []
        return force_strings(grouped)
    else:
        return {
            "Respuesta": "Parametros no válidos"
        }

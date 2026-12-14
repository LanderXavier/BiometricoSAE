from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models, schemas, services
from app.auth import get_current_user, require_admin
from app.database import get_db

router = APIRouter(prefix="/api/biometrico", tags=["Biométrico"])


@router.get("/hoy", response_model=schemas.Hoy)
def hoy(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    ahora = services.ahora_local()
    services.cerrar_olvidados(db, ahora)
    horario = services.horario_activo(db)
    reg = services.registro_del_dia(db, user.id, ahora)
    siguiente = services.siguiente_marca(reg, horario, ahora) if horario else None
    return {"ahora": ahora, "horario": horario, "registro": reg, "siguiente": siguiente}


@router.post("/timbrar", response_model=schemas.BiometricoOut)
def timbrar(data: schemas.TimbrarIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return services.timbrar(db, user, data.lugar, services.ahora_local())


@router.get("", response_model=list[schemas.BiometricoOut])
def listar(
    desde: date | None = None,
    hasta: date | None = None,
    user_id: int | None = None,
    id_area: int | None = None,
    limit: int = Query(default=500, le=2000),
    db: Session = Depends(get_db),
    current: models.User = Depends(get_current_user),
):
    services.cerrar_olvidados(db, services.ahora_local())
    query = select(models.Biometrico).join(models.User).order_by(models.Biometrico.fecha.desc(), models.User.apellidos)
    # Un empleado solo ve sus propias marcaciones
    if not current.is_admin:
        user_id = current.id
    if user_id:
        query = query.where(models.Biometrico.user_id == user_id)
    if id_area:
        query = query.where(models.User.id_area == id_area)
    if desde:
        query = query.where(models.Biometrico.fecha >= desde)
    if hasta:
        query = query.where(models.Biometrico.fecha <= hasta)
    return db.scalars(query.limit(limit)).all()


@router.put("/{reg_id}/salida", response_model=schemas.BiometricoOut, dependencies=[Depends(require_admin)])
def corregir_salida(reg_id: int, data: schemas.SalidaIn, db: Session = Depends(get_db)):
    """El administrador corrige la hora de salida (por ejemplo, una salida automática equivocada)."""
    reg = db.get(models.Biometrico, reg_id)
    if reg is None:
        raise services.error(404, "No se encontró ese registro")
    salida = datetime.combine(reg.fecha, data.salida)
    if salida <= reg.ingreso:
        raise services.error(422, f"La salida debe ser después del ingreso ({services.hhmm(reg.ingreso)}).")
    reg.salida = salida
    reg.salida_automatica = False
    db.commit()
    db.refresh(reg)
    return reg


@router.get("/dashboard", response_model=schemas.Dashboard, dependencies=[Depends(require_admin)])
def dashboard(db: Session = Depends(get_db)):
    ahora = services.ahora_local()
    services.cerrar_olvidados(db, ahora)
    registros = db.scalars(
        select(models.Biometrico).join(models.User)
        .where(models.Biometrico.fecha == ahora.date()).order_by(models.Biometrico.ingreso)
    ).all()
    con_registro = {r.user_id for r in registros}
    activos = db.scalars(select(models.User).where(models.User.is_active.is_(True)).order_by(models.User.apellidos)).all()
    pendientes = db.scalar(select(func.count()).select_from(models.Permiso).where(models.Permiso.estado == "pendiente"))
    return {
        "ahora": ahora,
        "horario": services.horario_activo(db),
        "empleados_activos": len(activos),
        "registros": registros,
        "sin_ingreso": [u for u in activos if u.id not in con_registro],
        "permisos_pendientes": pendientes,
    }

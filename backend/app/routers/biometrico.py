from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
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
    olvido = services.olvido_reciente(db, user.id, ahora)
    return {"ahora": ahora, "horario": horario, "registro": reg, "siguiente": siguiente, "olvido": olvido}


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


@router.post("/{reg_id}/aviso", response_model=schemas.BiometricoOut)
def responder_salida_automatica(
    reg_id: int, data: schemas.AvisoIn,
    db: Session = Depends(get_db), user: models.User = Depends(get_current_user),
):
    """El empleado dice si se quedó haciendo horas extra el día que el sistema cerró su salida."""
    reg = db.get(models.Biometrico, reg_id)
    if reg is None or reg.user_id != user.id:
        raise services.error(404, "No se encontró ese registro")
    if not reg.salida_automatica or reg.aviso_estado is not None:
        raise services.error(409, "Ese día ya tiene respuesta. Si hay que corregir algo, habla con el administrador.")
    reg.aviso_estado = "pendiente" if data.horas_extra else "sin_extra"
    reg.aviso_nota = data.nota.strip() or None
    db.commit()
    db.refresh(reg)
    return reg


@router.put("/{reg_id}/salida", response_model=schemas.BiometricoOut, dependencies=[Depends(require_admin)])
def corregir_salida(reg_id: int, data: schemas.SalidaIn, db: Session = Depends(get_db)):
    """El administrador pone la hora real de salida (por ejemplo, con las horas extra avisadas)."""
    reg = db.get(models.Biometrico, reg_id)
    if reg is None:
        raise services.error(404, "No se encontró ese registro")
    salida = datetime.combine(reg.fecha, data.salida)
    if salida <= reg.ingreso:
        raise services.error(422, f"La salida debe ser después del ingreso ({services.hhmm(reg.ingreso)}).")
    reg.salida = salida
    reg.salida_automatica = False
    if reg.aviso_estado == "pendiente":
        reg.aviso_estado = "resuelto"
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
    avisos = db.scalars(
        select(models.Biometrico).where(models.Biometrico.aviso_estado == "pendiente").order_by(models.Biometrico.fecha)
    ).all()
    return {
        "ahora": ahora,
        "horario": services.horario_activo(db),
        "empleados_activos": len(activos),
        "registros": registros,
        "sin_ingreso": [u for u in activos if u.id not in con_registro],
        "avisos": avisos,
    }

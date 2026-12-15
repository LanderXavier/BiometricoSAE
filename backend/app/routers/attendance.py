from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models, schemas, services
from app.auth import get_current_user, require_admin
from app.config import ADMIN_USERNAME
from app.database import get_db

router = APIRouter(prefix="/api/biometrico", tags=["Biométrico"])


@router.get("/hoy", response_model=schemas.Today)
def today(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    now = services.local_now()
    services.close_forgotten(db, now)
    schedule = services.active_schedule(db)
    rec = services.day_record(db, user.id, now)
    next_mark = services.next_mark(rec, schedule, now) if schedule else None
    return {"ahora": now, "horario": schedule, "registro": rec, "siguiente": next_mark}


@router.post("/timbrar", response_model=schemas.AttendanceOut)
def punch(data: schemas.PunchIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    # La cuenta admin del sistema no es una persona: no timbra
    if user.username.lower() == ADMIN_USERNAME.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta del sistema no timbra")
    return services.punch(db, user, data.lugar, services.local_now())


@router.get("", response_model=list[schemas.AttendanceOut])
def list_all(
    desde: date | None = None,
    hasta: date | None = None,
    user_id: int | None = None,
    id_area: int | None = None,
    limit: int = Query(default=500, le=2000),
    db: Session = Depends(get_db),
    current: models.User = Depends(get_current_user),
):
    services.close_forgotten(db, services.local_now())
    query = select(models.Attendance).join(models.User).order_by(models.Attendance.fecha.desc(), models.User.apellidos)
    # Un empleado solo ve sus propias marcaciones
    if not current.is_admin:
        user_id = current.id
    if user_id:
        query = query.where(models.Attendance.user_id == user_id)
    if id_area:
        query = query.where(models.User.id_area == id_area)
    if desde:
        query = query.where(models.Attendance.fecha >= desde)
    if hasta:
        query = query.where(models.Attendance.fecha <= hasta)
    return db.scalars(query.limit(limit)).all()


@router.put("/{record_id}/salida", response_model=schemas.AttendanceOut, dependencies=[Depends(require_admin)])
def fix_clock_out(record_id: int, data: schemas.ClockOutIn, db: Session = Depends(get_db)):
    """El administrador corrige la hora de salida (por ejemplo, una salida automática equivocada)."""
    rec = db.get(models.Attendance, record_id)
    if rec is None:
        raise services.error(404, "No se encontró ese registro")
    salida = datetime.combine(rec.fecha, data.salida)
    if salida <= rec.ingreso:
        raise services.error(422, f"La salida debe ser después del ingreso ({services.hhmm(rec.ingreso)}).")
    rec.salida = salida
    rec.salida_automatica = False
    db.commit()
    db.refresh(rec)
    return rec


@router.get("/dashboard", response_model=schemas.Dashboard, dependencies=[Depends(require_admin)])
def dashboard(db: Session = Depends(get_db)):
    now = services.local_now()
    services.close_forgotten(db, now)
    records = db.scalars(
        select(models.Attendance).join(models.User)
        .where(models.Attendance.fecha == now.date()).order_by(models.Attendance.ingreso)
    ).all()
    with_record = {r.user_id for r in records}
    active_ones = db.scalars(select(models.User).where(models.User.is_active.is_(True)).order_by(models.User.apellidos)).all()
    pending = db.scalar(select(func.count()).select_from(models.Permission).where(models.Permission.estado == "pendiente"))
    return {
        "ahora": now,
        "horario": services.active_schedule(db),
        "empleados_activos": len(active_ones),
        "registros": records,
        "sin_ingreso": [u for u in active_ones if u.id not in with_record],
        "permisos_pendientes": pending,
    }

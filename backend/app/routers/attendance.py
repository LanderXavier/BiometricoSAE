from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import models, schemas, services
from app.auth import get_current_user, require_admin
from app.config import ACTIVITIES_SINCE, ADMIN_USERNAME
from app.database import get_db

router = APIRouter(prefix="/api/biometrico", tags=["Biométrico"])


@router.get("/hoy", response_model=schemas.Today)
def today(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    now = services.local_now()
    services.close_forgotten(db, now)
    schedule = services.active_schedule(db)
    rec = services.day_record(db, user.id, now)
    next_mark = services.next_mark(rec, schedule, now) if schedule else None
    return {"ahora": now, "horario": schedule, "registro": rec, "siguiente": next_mark,
            "horas_actividades": services.activity_hours(db, user.id, now.date()),
            "pendientes": [{"registro": r, "horas_actividades": services.activity_hours(db, user.id, r.fecha)}
                           for r in services.pending_days(db, user.id)]}


@router.post("/timbrar", response_model=schemas.AttendanceOut)
def punch(data: schemas.PunchIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    # La cuenta admin del sistema no es una persona: no timbra
    if user.username.lower() == ADMIN_USERNAME.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta del sistema no timbra")
    return services.punch(db, user, data.lugar, services.local_now(), data.actividades)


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


@router.get("/actividades", response_model=list[schemas.AttendanceOut])
def activities(
    desde: date | None = None,
    hasta: date | None = None,
    db: Session = Depends(get_db),
    current: models.User = Depends(get_current_user),
):
    """Jornadas cerradas con actividades o pendientes de ellas.

    El admin y el Director Ejecutivo ven todas; el responsable, las de su área; el resto, las suyas.
    """
    services.close_forgotten(db, services.local_now())
    query = (select(models.Attendance).join(models.User).where(
                models.Attendance.salida.is_not(None),
                or_(models.Attendance.actividades.any(), models.Attendance.fecha >= ACTIVITIES_SINCE))
             .order_by(models.Attendance.fecha.desc(), models.User.apellidos))
    visible = services.visible_user_ids(current)
    if visible is not None:
        query = query.where(models.Attendance.user_id.in_(visible))
    if desde:
        query = query.where(models.Attendance.fecha >= desde)
    if hasta:
        query = query.where(models.Attendance.fecha <= hasta)
    return db.scalars(query.limit(1000)).all()


@router.post("/{record_id}/actividades", response_model=schemas.AttendanceOut)
def add_activities(record_id: int, data: schemas.ActivitiesIn, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    """Completa las actividades de una jornada que se cerró sin ellas (por ejemplo, salida automática)."""
    rec = db.get(models.Attendance, record_id)
    if rec is None or rec.user_id != user.id:
        raise services.error(404, "No se encontró esa jornada")
    if not rec.actividades_pendientes:
        raise services.error(409, "Esa jornada no tiene actividades pendientes.")
    services.save_activities(db, rec, data.actividades)
    db.commit()
    db.refresh(rec)
    return rec


@router.put("/{record_id}/salida", response_model=schemas.AttendanceOut)
def fix_clock_out(record_id: int, data: schemas.ClockOutIn, db: Session = Depends(get_db),
                  current: models.User = Depends(require_admin)):
    """El administrador corrige la hora de salida (por ejemplo, una salida automática equivocada)."""
    rec = db.get(models.Attendance, record_id)
    if rec is None:
        raise services.error(404, "No se encontró ese registro")
    if rec.user_id == current.id:
        raise services.error(403, "No puedes corregir tus propias marcaciones. Pídeselo a otro administrador.")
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

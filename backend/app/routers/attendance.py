from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app import models, reports, schemas, services
from app.auth import get_current_user, require_admin
from app.config import ACTIVITIES_SINCE, ADMIN_USERNAME
from app.database import get_db
from app.routers.permissions import can_review, notify, notify_approvers

# Hasta cuántos días atrás se puede registrar un día sin timbrar
MISSED_DAY_LIMIT = 31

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
    query = select(models.Attendance).join(models.User, models.Attendance.user_id == models.User.id).order_by(models.Attendance.fecha.desc(), models.User.apellidos)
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
    query = (select(models.Attendance).join(models.User, models.Attendance.user_id == models.User.id).where(
                or_(models.Attendance.salida.is_not(None), models.Attendance.sin_timbrar),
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


@router.get("/usuarios-actividades", response_model=list[schemas.UserBrief])
def activity_users(db: Session = Depends(get_db), current: models.User = Depends(get_current_user)):
    """Empleados cuyas actividades puede ver quien consulta (para elegir el reporte mensual)."""
    query = (select(models.User).where(
        models.User.is_active.is_(True),
        func.lower(models.User.username) != ADMIN_USERNAME.lower(),
    ).order_by(models.User.apellidos, models.User.nombres))
    visible = services.visible_user_ids(current)
    if visible is not None:
        query = query.where(models.User.id.in_(visible))
    return db.scalars(query).all()


@router.get("/reporte-mensual")
def monthly_report(mes: str | None = None, user_id: int | None = None,
                   db: Session = Depends(get_db), current: models.User = Depends(get_current_user)):
    """Reporte mensual en Excel con la plantilla de control de actividades."""
    mes = mes or services.local_now().strftime("%Y-%m")
    target = current
    if user_id is not None and user_id != current.id:
        target = db.get(models.User, user_id)
        if target is None:
            raise services.error(404, "No se encontró ese empleado")
        if not services.approves_all(current) and not (
            target.area is not None and target.area.responsable_id == current.id
        ):
            raise services.error(403, "Solo puedes descargar el reporte de tus propias actividades.")
    services.close_forgotten(db, services.local_now())
    content = reports.build_report(db, target, mes)
    filename = f"reporte-actividades-{target.username}-{mes}.xlsx"
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{record_id}/actividades", response_model=schemas.AttendanceOut)
def add_activities(record_id: int, data: schemas.ActivitiesIn, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    """Completa las actividades pendientes de una jornada (por ejemplo, salida automática) o corrige las de un día
    del mes en curso. Lo de meses anteriores queda fijo: ya se entregó en el informe."""
    rec = db.get(models.Attendance, record_id)
    if rec is None or rec.user_id != user.id:
        raise services.error(404, "No se encontró esa jornada")
    today = services.local_now().date()
    if rec.salida is None and not rec.sin_timbrar:
        raise services.error(409, "Las actividades se registran al marcar la salida.")
    if not rec.actividades_pendientes and (rec.fecha.year, rec.fecha.month) != (today.year, today.month):
        raise services.error(409, "Solo puedes cambiar las actividades de este mes.")
    if rec.estado == "rechazado":
        raise services.error(409, "Ese día sin timbrar fue rechazado.")
    services.save_activities(db, rec, data.actividades)
    db.commit()
    db.refresh(rec)
    return rec


@router.get("/horas-actividades")
def available_hours(fecha: date, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Máximo de horas de actividades de ese día: la jornada menos los permisos aprobados del usuario."""
    return {"horas": round(services.activity_hours(db, user.id, fecha), 2)}


@router.get("/sin-timbrar", response_model=list[date])
def my_missed_days(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Días hábiles en los que no timbró: salen en Actividades para registrarlos."""
    if user.username.lower() == ADMIN_USERNAME.lower():
        return []
    return services.missed_days(db, user, services.local_now().date(), MISSED_DAY_LIMIT)


@router.post("/sin-timbrar", response_model=schemas.AttendanceOut, status_code=status.HTTP_201_CREATED)
def register_missed_day(data: schemas.MissedDayIn, tasks: BackgroundTasks, db: Session = Depends(get_db),
                        user: models.User = Depends(get_current_user)):
    """Día que no se pudo timbrar: se registra con sus actividades y queda por aprobar del jefe o un admin."""
    if user.username.lower() == ADMIN_USERNAME.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta del sistema no timbra")
    today = services.local_now().date()
    if data.fecha >= today:
        raise services.error(422, "Solo se registran días que ya pasaron. Hoy timbra normalmente.")
    if data.fecha < today - timedelta(days=MISSED_DAY_LIMIT):
        raise services.error(422, f"Solo puedes registrar días de los últimos {MISSED_DAY_LIMIT} días.")
    if data.fecha.weekday() >= 5:
        raise services.error(422, "Ese día es fin de semana.")
    if db.scalar(select(models.Attendance.id).where(models.Attendance.user_id == user.id, models.Attendance.fecha == data.fecha)):
        raise services.error(409, "Ese día ya tiene registro. Si faltan actividades, edítalas desde Actividades.")
    if services.activity_hours(db, user.id, data.fecha) == 0:
        raise services.error(422, "Ese día tienes permiso de día completo: no hace falta registrarlo.")
    rec = models.Attendance(user_id=user.id, fecha=data.fecha, lugar=data.lugar, sin_timbrar=True,
                            estado="por_aprobar")
    db.add(rec)
    db.flush()
    services.save_activities(db, rec, data.actividades)
    notify_approvers(db, tasks, user, f"registró el {data.fecha:%d/%m/%Y} sin timbrar y espera tu aprobación.",
                     attendance_id=rec.id)
    db.commit()
    db.refresh(rec)
    return rec


@router.put("/{record_id}/revisar", response_model=schemas.AttendanceOut)
def review_missed_day(record_id: int, data: schemas.ReviewIn, tasks: BackgroundTasks, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    rec = db.get(models.Attendance, record_id)
    if rec is None or not rec.sin_timbrar:
        raise services.error(404, "No se encontró ese día sin timbrar")
    if not can_review(user, rec):
        raise services.error(403, "Solo un administrador, el Director Ejecutivo o el responsable del área puede aprobarlo; nunca el propio.")
    if rec.estado != "por_aprobar":
        raise services.error(409, "Ese día ya fue revisado.")
    rec.estado = "aprobado" if data.aprobado else "rechazado"
    rec.revisado_por = user.id
    # Ya lo revisó alguien: a los demás aprobadores deja de salirles como nuevo
    db.execute(update(models.Notification).where(models.Notification.biometrico_id == rec.id).values(leida=True))
    notify(db, tasks, [rec.user_id], f"Tu día sin timbrar del {rec.fecha:%d/%m/%Y} fue {rec.estado} por {user.nombres} {user.apellidos}.",
           attendance_id=rec.id)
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
    if rec.sin_timbrar:
        raise services.error(409, "Un día sin timbrar no tiene horas que corregir.")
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
        select(models.Attendance).join(models.User, models.Attendance.user_id == models.User.id)
        .where(models.Attendance.fecha == now.date()).order_by(models.Attendance.ingreso)
    ).all()
    with_record = {r.user_id for r in records}
    active_ones = db.scalars(select(models.User).where(models.User.is_active.is_(True)).order_by(models.User.apellidos)).all()
    pending = db.scalar(select(func.count()).select_from(models.Permission).where(
        models.Permission.estado == "pendiente", models.Permission.con_firma_solicitante.is_(True)))
    return {
        "ahora": now,
        "horario": services.active_schedule(db),
        "empleados_activos": len(active_ones),
        "registros": records,
        "sin_ingreso": [u for u in active_ones if u.id not in with_record],
        "permisos_pendientes": pending,
    }

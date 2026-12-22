"""Reglas del biométrico.

Viven aparte de los routers para poder leerlas y probarlas en un solo lugar.
La hora siempre la decide el servidor (zona de config.TIMEZONE), nunca el navegador.
"""
import re
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app import models
from app.config import ACTIVITIES_SINCE, ADMIN_USERNAME, HORA_PRUEBA, TIMEZONE


def username_for(db: Session, user: models.User) -> str:
    """Usuario de ingreso: primer nombre.primer apellido en minúsculas (Lánder López -> lander.lopez).

    No depende del área, así no cambia si la persona se mueve. Si se repite se numera (lander.lopez2).
    """
    def word(text: str) -> str:
        first = (text or "").split()[0] if (text or "").strip() else ""
        plain = unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode()
        return re.sub(r"[^a-z0-9]", "", plain.lower())

    # La cuenta del administrador del sistema conserva su usuario fijo (admin)
    if user.username and user.username.lower() == ADMIN_USERNAME.lower():
        return user.username
    first, last = word(user.nombres), word(user.apellidos)
    if not first or not last:
        return user.username
    n = 1
    while True:
        candidate = f"{first}.{last}{n if n > 1 else ''}"
        taken = db.scalar(select(models.User.id).where(
            func.lower(models.User.username) == candidate, models.User.id != user.id))
        if not taken:
            return candidate
        n += 1


def refresh_usernames(db: Session, users) -> None:
    # flush tras cada uno: la sesión no hace autoflush y dos iguales podrían quedar con el mismo usuario
    for user in users:
        user.username = username_for(db, user)
        db.flush()


WORKDAY_HOURS = 8


def approves_all(user: models.User) -> bool:
    """Admin del sistema o cargo ejecutivo (Director Ejecutivo): aprueba permisos y ve a la gente de todas las áreas."""
    return user.is_admin or (user.rol is not None and user.rol.nivel == "ejecutivo")


def visible_user_ids(user: models.User):
    """A quién puede ver: None = a todos; si no, a sí mismo y a la gente del área de la que es responsable."""
    if approves_all(user):
        return None
    in_their_area = select(models.User.id).join(models.Area, models.User.id_area == models.Area.id).where(
        models.Area.responsable_id == user.id)
    return select(models.User.id).where(or_(models.User.id == user.id, models.User.id.in_(in_their_area)))


def activity_hours(db: Session, user_id: int, fecha) -> float:
    """Horas para repartir en actividades: la jornada menos las horas de permiso aprobado ese día."""
    permissions = db.scalars(select(models.Permission).where(
        models.Permission.user_id == user_id, models.Permission.estado == "aprobado",
        models.Permission.fecha <= fecha,
        func.coalesce(models.Permission.fecha_fin, models.Permission.fecha) >= fecha,
    ))
    off = 0.0
    for p in permissions:
        if p.hora_desde is None or p.hora_hasta is None:
            return 0.0  # permiso de día completo
        off += (datetime.combine(fecha, p.hora_hasta) - datetime.combine(fecha, p.hora_desde)).seconds / 3600
    return max(0.0, WORKDAY_HOURS - off)


def missed_days(db: Session, user: models.User, today, limit_days: int) -> list:
    """Días hábiles sin ningún registro, para sugerir registrarlos como "sin timbrar".

    Desde el más reciente de: hace limit_days, ACTIVITIES_SINCE o el día que se creó el usuario. Sin los de permiso de día completo.
    """
    start = max(today - timedelta(days=limit_days), ACTIVITIES_SINCE, user.created_at.date())
    taken = set(db.scalars(select(models.Attendance.fecha).where(
        models.Attendance.user_id == user.id, models.Attendance.fecha >= start)).all())
    days = (start + timedelta(days=n) for n in range((today - start).days))
    return [d for d in days if d.weekday() < 5 and d not in taken and activity_hours(db, user.id, d) > 0]


def save_activities(db: Session, rec: models.Attendance, activities) -> None:
    """Mínimo una actividad y, entre todas, no más que la jornada menos las horas de permiso de ese día."""
    available = activity_hours(db, rec.user_id, rec.fecha)
    total = sum(a.horas for a in activities)
    if available > 0 and not activities:
        raise error(422, "Registra al menos una actividad de lo que hiciste ese día.")
    if total > available + 0.001:
        raise error(422, f"Las actividades suman {total:g} h y el máximo de ese día es {available:g} h "
                         f"({WORKDAY_HOURS} h de jornada menos las horas de permiso).")
    rec.actividades = [
        models.Activity(
            descripcion=a.descripcion.strip(),
            horas=a.horas,
            productos_entregados=a.productos_entregados,
            anexos=a.anexos,
        )
        for a in activities
    ]
    # El aviso de actividades pendientes de esa jornada ya no hace falta
    db.execute(update(models.Notification).where(models.Notification.biometrico_id == rec.id).values(leida=True))


def pending_days(db: Session, user_id: int) -> list[models.Attendance]:
    return db.scalars(select(models.Attendance).where(
        models.Attendance.user_id == user_id, models.Attendance.salida.is_not(None),
        models.Attendance.fecha >= ACTIVITIES_SINCE, ~models.Attendance.actividades.any(),
    ).order_by(models.Attendance.fecha)).all()


def local_now() -> datetime:
    # Hora local sin zona: así se guarda y así se compara con el horario
    now = datetime.now(ZoneInfo(TIMEZONE)).replace(tzinfo=None, microsecond=0)
    if HORA_PRUEBA:
        hour, minute = map(int, HORA_PRUEBA.split(":"))
        now = now.replace(hour=hour, minute=minute, second=0)
    return now


def error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def hhmm(t) -> str:
    return t.strftime("%H:%M")


def active_schedule(db: Session) -> models.Schedule | None:
    return db.scalar(select(models.Schedule).where(models.Schedule.is_active.is_(True)))


def day_record(db: Session, user_id: int, now: datetime) -> models.Attendance | None:
    return db.scalar(select(models.Attendance).where(
        models.Attendance.user_id == user_id, models.Attendance.fecha == now.date()
    ))


def clock_in_limit(fecha, schedule: models.Schedule) -> datetime:
    """Hasta esta hora el ingreso no cuenta como atraso (hora de ingreso + tolerancia)."""
    return datetime.combine(fecha, schedule.hora_ingreso) + timedelta(minutes=schedule.minutos_tolerancia)


def clock_out_limit(fecha, schedule: models.Schedule) -> datetime:
    """Pasada esta hora el sistema pone la salida a quien no la marcó (no hay horas extra)."""
    return datetime.combine(fecha, schedule.salida) + timedelta(minutes=schedule.minutos_cierre)


def lunch_return_limit(fecha, schedule: models.Schedule) -> datetime:
    """Pasada esta hora el sistema pone el regreso del almuerzo a quien salió y no lo marcó."""
    return datetime.combine(fecha, schedule.regreso_almuerzo) + timedelta(minutes=schedule.minutos_cierre)


def close_forgotten(db: Session, now: datetime):
    """Pone el regreso del almuerzo y la salida a las jornadas que quedaron abiertas pasado el límite.

    Se llama al leer o timbrar (no hace falta un proceso programado).
    shortcut: usa el horario activo de hoy también para días anteriores; guardar el horario por día si algún día cambian seguido.
    """
    schedule = active_schedule(db)
    if schedule is None:
        return
    open_records = db.scalars(select(models.Attendance).where(
        models.Attendance.salida.is_(None), models.Attendance.fecha <= now.date(),
        models.Attendance.sin_timbrar.is_(False),
    )).all()
    # Regreso olvidado: se pone el tiempo de almuerzo permitido (sin pasarse de la ventana), sin exceso
    returns = [rec for rec in open_records
               if rec.almuerzo and not rec.regreso_almuerzo and now > lunch_return_limit(rec.fecha, schedule)]
    for rec in returns:
        rec.regreso_almuerzo = max(rec.almuerzo, min(
            rec.almuerzo + timedelta(minutes=schedule.minutos_almuerzo),
            datetime.combine(rec.fecha, schedule.regreso_almuerzo),
        ))
        rec.regreso_automatico = True
    closed = [rec for rec in open_records if now > clock_out_limit(rec.fecha, schedule)]
    for rec in closed:
        # Nunca antes del ingreso (por si alguien entró después de la hora de salida)
        rec.salida = max(datetime.combine(rec.fecha, schedule.salida), rec.ingreso)
        rec.salida_automatica = True
        if rec.fecha >= ACTIVITIES_SINCE:
            db.add(models.Notification(user_id=rec.user_id, biometrico_id=rec.id, created_at=now, mensaje=(
                f"Tu jornada del {rec.fecha:%d/%m} se cerró sola. Registra tus actividades para que ese día quede confirmado.")))
    if closed or returns:
        db.commit()


def next_mark(rec: models.Attendance | None, schedule: models.Schedule, now: datetime) -> str | None:
    if rec is None:
        return "ingreso"
    if rec.salida:
        return None
    if rec.regreso_almuerzo:
        return "salida"
    if rec.almuerzo:
        return "regreso_almuerzo"
    # Si ya cerró la ventana de almuerzo y no salió a almorzar, lo que sigue es la salida
    return "salida" if now.time() > schedule.regreso_almuerzo else "almuerzo"


def punch(db: Session, user: models.User, lugar: str, now: datetime, activities=()) -> models.Attendance:
    """Registra la siguiente marca del día aplicando las reglas del horario activo."""
    schedule = active_schedule(db)
    if schedule is None:
        raise error(status.HTTP_409_CONFLICT, "No hay un horario activo. Pide al administrador que configure uno.")

    close_forgotten(db, now)
    rec = day_record(db, user.id, now)
    mark = next_mark(rec, schedule, now)
    time_of_day = now.time()

    if mark is None:
        raise error(status.HTTP_409_CONFLICT, "Ya registraste tu salida de hoy. La jornada está completa.")

    cutoff = clock_out_limit(now.date(), schedule)
    if mark == "ingreso" and now > cutoff:
        raise error(422, f"La jornada de hoy ya terminó (se podía marcar hasta las {hhmm(cutoff)}). "
                         "Si necesitas faltar o salir antes, pide un permiso.")

    if mark == "ingreso":
        # Llegar tarde no bloquea el ingreso: queda marcado como atraso
        rec = models.Attendance(
            user_id=user.id, fecha=now.date(), lugar=lugar, ingreso=now,
            atraso=now > clock_in_limit(now.date(), schedule),
        )
        db.add(rec)

    elif mark == "almuerzo":
        if time_of_day < schedule.almuerzo:
            raise error(422, f"El almuerzo se puede marcar desde las {hhmm(schedule.almuerzo)}.")
        rec.almuerzo = now

    elif mark == "regreso_almuerzo":
        # No se marca exceso de almuerzo (decisión del 2026-12-16); la columna queda para bases viejas
        rec.regreso_almuerzo = now

    elif mark == "salida":
        if time_of_day < schedule.salida:
            raise error(422, f"La salida se puede marcar desde las {hhmm(schedule.salida)}.")
        save_activities(db, rec, activities)
        rec.salida = now

    db.commit()
    db.refresh(rec)
    return rec

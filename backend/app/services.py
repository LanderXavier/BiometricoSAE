"""Reglas del biométrico.

Viven aparte de los routers para poder leerlas y probarlas en un solo lugar.
La hora siempre la decide el servidor (zona de config.TIMEZONE), nunca el navegador.
"""
import re
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models
from app.config import ADMIN_USERNAME, TIMEZONE


def username_for(db: Session, user: models.User) -> str:
    """Usuario de ingreso: primer nombre + primer apellido + _ + iniciales del área (Lander López, DAC -> LanderLopez_DAC).

    Si ya existe otra persona igual en la misma área se numera (LanderLopez2_DAC). Sin área se deja el que tenía.
    """
    def word(text: str) -> str:
        first = (text or "").split()[0] if (text or "").strip() else ""
        plain = unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode()
        return re.sub(r"[^A-Za-z0-9]", "", plain).capitalize()

    # La cuenta del administrador del sistema conserva su usuario fijo (admin)
    if user.username and user.username.lower() == ADMIN_USERNAME.lower():
        return user.username
    base = word(user.nombres) + word(user.apellidos)
    area = db.get(models.Area, user.id_area) if user.id_area else None
    if not base or area is None:
        return user.username
    n = 1
    while True:
        candidate = f"{base}{n if n > 1 else ''}_{area.iniciales.upper()}"
        taken = db.scalar(select(models.User.id).where(
            func.lower(models.User.username) == candidate.lower(), models.User.id != user.id))
        if not taken:
            return candidate
        n += 1


def refresh_usernames(db: Session, users) -> None:
    # flush tras cada uno: la sesión no hace autoflush y dos iguales podrían quedar con el mismo usuario
    for user in users:
        user.username = username_for(db, user)
        db.flush()


def local_now() -> datetime:
    # Hora local sin zona: así se guarda y así se compara con el horario
    return datetime.now(ZoneInfo(TIMEZONE)).replace(tzinfo=None, microsecond=0)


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
        models.Attendance.salida.is_(None), models.Attendance.fecha <= now.date()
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


def punch(db: Session, user: models.User, lugar: str, now: datetime) -> models.Attendance:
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
        # El regreso siempre se registra para no dejar al empleado sin poder marcar la salida;
        # si se pasó de la ventana o de los minutos permitidos queda como exceso de almuerzo
        cutoff = rec.almuerzo + timedelta(minutes=schedule.minutos_almuerzo)
        rec.exceso_almuerzo = now > cutoff or time_of_day > schedule.regreso_almuerzo
        rec.regreso_almuerzo = now

    elif mark == "salida":
        if time_of_day < schedule.salida:
            raise error(422, f"La salida se puede marcar desde las {hhmm(schedule.salida)}.")
        rec.salida = now

    db.commit()
    db.refresh(rec)
    return rec

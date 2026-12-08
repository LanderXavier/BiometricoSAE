"""Reglas del biométrico.

Viven aparte de los routers para poder leerlas y probarlas en un solo lugar.
La hora siempre la decide el servidor (zona de config.TIMEZONE), nunca el navegador.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import TIMEZONE


def ahora_local() -> datetime:
    # Hora local sin zona: así se guarda y así se compara con el horario
    return datetime.now(ZoneInfo(TIMEZONE)).replace(tzinfo=None, microsecond=0)


def error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def hhmm(t) -> str:
    return t.strftime("%H:%M")


def horario_activo(db: Session) -> models.Horario | None:
    return db.scalar(select(models.Horario).where(models.Horario.is_active.is_(True)))


def registro_del_dia(db: Session, user_id: int, ahora: datetime) -> models.Biometrico | None:
    return db.scalar(select(models.Biometrico).where(
        models.Biometrico.user_id == user_id, models.Biometrico.fecha == ahora.date()
    ))


def siguiente_marca(reg: models.Biometrico | None, horario: models.Horario, ahora: datetime) -> str | None:
    if reg is None:
        return "ingreso"
    if reg.salida:
        return None
    if reg.regreso_almuerzo:
        return "salida"
    if reg.almuerzo:
        return "regreso_almuerzo"
    # Si ya cerró la ventana de almuerzo y no salió a almorzar, lo que sigue es la salida
    return "salida" if ahora.time() > horario.regreso_almuerzo else "almuerzo"


def timbrar(db: Session, user: models.User, lugar: str, ahora: datetime) -> models.Biometrico:
    """Registra la siguiente marca del día aplicando las reglas del horario activo."""
    horario = horario_activo(db)
    if horario is None:
        raise error(status.HTTP_409_CONFLICT, "No hay un horario activo. Pide al administrador que configure uno.")

    reg = registro_del_dia(db, user.id, ahora)
    marca = siguiente_marca(reg, horario, ahora)
    hora = ahora.time()

    if marca is None:
        raise error(status.HTTP_409_CONFLICT, "Ya registraste tu salida de hoy. La jornada está completa.")

    if marca == "ingreso":
        # Llegar tarde no bloquea el ingreso: queda marcado como atraso
        reg = models.Biometrico(
            user_id=user.id, fecha=ahora.date(), lugar=lugar, ingreso=ahora,
            atraso=hora > horario.hora_ingreso,
        )
        db.add(reg)

    elif marca == "almuerzo":
        if hora < horario.almuerzo:
            raise error(422, f"El almuerzo se puede marcar desde las {hhmm(horario.almuerzo)}.")
        reg.almuerzo = ahora

    elif marca == "regreso_almuerzo":
        # El regreso siempre se registra para no dejar al empleado sin poder marcar la salida;
        # si se pasó de la ventana o de los minutos permitidos queda como exceso de almuerzo
        limite = reg.almuerzo + timedelta(minutes=horario.minutos_almuerzo)
        reg.exceso_almuerzo = ahora > limite or hora > horario.regreso_almuerzo
        reg.regreso_almuerzo = ahora

    elif marca == "salida":
        if hora < horario.salida:
            raise error(422, f"La salida se puede marcar desde las {hhmm(horario.salida)}.")
        reg.salida = ahora

    db.commit()
    db.refresh(reg)
    return reg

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


# La salida se puede marcar hasta una hora después de la del horario; pasado eso el sistema la cierra sola
MARGEN_SALIDA = timedelta(hours=1)


def limite_salida(fecha, horario: models.Horario) -> datetime:
    return datetime.combine(fecha, horario.salida) + MARGEN_SALIDA


def cerrar_olvidados(db: Session, ahora: datetime):
    """Pone la salida del horario a las jornadas que quedaron abiertas pasado el límite.

    Se llama al leer o timbrar (no hace falta un proceso programado).
    shortcut: usa el horario activo de hoy también para días anteriores; guardar el horario por día si algún día cambian seguido.
    """
    horario = horario_activo(db)
    if horario is None:
        return
    abiertos = db.scalars(select(models.Biometrico).where(
        models.Biometrico.salida.is_(None), models.Biometrico.fecha <= ahora.date()
    )).all()
    cerrados = [reg for reg in abiertos if ahora > limite_salida(reg.fecha, horario)]
    for reg in cerrados:
        # Nunca antes del ingreso (por si alguien entró después de la hora de salida)
        reg.salida = max(datetime.combine(reg.fecha, horario.salida), reg.ingreso)
        reg.salida_automatica = True
    if cerrados:
        db.commit()


def olvido_reciente(db: Session, user_id: int, ahora: datetime) -> models.Biometrico | None:
    """Última salida automática de la semana que el empleado no ha respondido o que sigue pendiente."""
    return db.scalar(select(models.Biometrico).where(
        models.Biometrico.user_id == user_id,
        models.Biometrico.salida_automatica.is_(True),
        models.Biometrico.fecha >= ahora.date() - timedelta(days=7),
        (models.Biometrico.aviso_estado.is_(None)) | (models.Biometrico.aviso_estado == "pendiente"),
    ).order_by(models.Biometrico.fecha.desc()).limit(1))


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

    cerrar_olvidados(db, ahora)
    reg = registro_del_dia(db, user.id, ahora)
    marca = siguiente_marca(reg, horario, ahora)
    hora = ahora.time()

    if marca is None:
        raise error(status.HTTP_409_CONFLICT, "Ya registraste tu salida de hoy. La jornada está completa.")

    limite = limite_salida(ahora.date(), horario)
    if marca == "ingreso" and ahora > limite:
        raise error(422, f"La jornada de hoy ya terminó (se podía marcar hasta las {hhmm(limite)}). "
                         "Si estás trabajando fuera de horario, avísale al administrador.")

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

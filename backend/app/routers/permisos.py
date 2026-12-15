import asyncio
import json

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app import models, push, schemas, services
from app.auth import get_current_user, oauth2_scheme, usuario_del_token
from app.config import VAPID_PUBLIC_KEY
from app.database import SessionLocal, get_db

permisos = APIRouter(prefix="/api/permisos", tags=["Permisos"])
notificaciones = APIRouter(prefix="/api/notificaciones", tags=["Notificaciones"])


def notificar(db: Session, tareas: BackgroundTasks, user_ids, mensaje: str, permiso_id: int | None = None):
    # Hora local, como las marcaciones (el now() de la base puede estar en UTC)
    ahora = services.ahora_local()
    db.add_all(models.Notificacion(user_id=uid, mensaje=mensaje, created_at=ahora, permiso_id=permiso_id) for uid in user_ids)
    # El push sale después de responder; si el endpoint falla antes del commit, no se envía
    tareas.add_task(push.enviar, list(user_ids), mensaje)


def describir(p: models.Permiso) -> str:
    cuando = p.fecha.strftime("%d/%m/%Y")
    if p.hora_desde:
        return f"{cuando} de {services.hhmm(p.hora_desde)} a {services.hhmm(p.hora_hasta)}"
    return f"{cuando} (día completo)"


@permisos.get("", response_model=list[schemas.PermisoOut])
def listar(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = select(models.Permiso).order_by(models.Permiso.estado != "pendiente", models.Permiso.fecha.desc()).limit(300)
    # El admin y el Director Ejecutivo ven todos; el responsable de un área, los suyos y los de su gente; el resto, solo los suyos
    if not aprueba_todo(user):
        de_su_area = select(models.User.id).join(models.Area, models.User.id_area == models.Area.id).where(
            models.Area.responsable_id == user.id)
        query = query.where(or_(models.Permiso.user_id == user.id, models.Permiso.user_id.in_(de_su_area)))
    return db.scalars(query).all()


def validar_futuro(data: schemas.PermisoIn):
    ahora = services.ahora_local()
    # Solo a futuro: un día posterior, o una hora posterior de hoy
    if data.fecha < ahora.date() or (data.fecha == ahora.date() and (data.hora_desde is None or data.hora_desde <= ahora.time())):
        raise services.error(422, "El permiso debe ser para un día posterior o para una hora que todavía no llega.")


def resolver_avisos(db: Session, permiso_id: int):
    """El permiso ya se atendió (revisado, cambiado o eliminado): sus avisos dejan de salir como nuevos para todos."""
    db.execute(update(models.Notificacion).where(models.Notificacion.permiso_id == permiso_id).values(leida=True))


def aprueba_todo(user: models.User) -> bool:
    """Admin del sistema o cargo ejecutivo (Director Ejecutivo): aprueba los permisos de todas las áreas."""
    return user.is_admin or (user.rol is not None and user.rol.nivel == "ejecutivo")


def puede_revisar(user: models.User, permiso: models.Permiso) -> bool:
    """Aprueban los admins, el Director Ejecutivo y el responsable del área del que pide; nunca el propio."""
    area = permiso.user.area
    return permiso.user_id != user.id and (aprueba_todo(user) or (area is not None and area.responsable_id == user.id))


def avisar_aprobadores(db: Session, tareas: BackgroundTasks, user: models.User, mensaje: str, permiso_id: int | None = None):
    responsable = user.area.responsable_id if user.area else None
    ids = db.scalars(select(models.User.id).outerjoin(models.Rol, models.User.id_rol == models.Rol.id).where(
        or_(models.User.is_admin.is_(True), models.Rol.nivel == "ejecutivo", models.User.id == responsable),
        models.User.is_active.is_(True), models.User.id != user.id,
    )).all()
    notificar(db, tareas, ids, f"{user.nombres} {user.apellidos} {mensaje}", permiso_id)


def buscar(db: Session, permiso_id: int) -> models.Permiso:
    permiso = db.get(models.Permiso, permiso_id)
    if permiso is None:
        raise services.error(404, "No se encontró ese permiso")
    return permiso


@permisos.post("", response_model=schemas.PermisoOut, status_code=status.HTTP_201_CREATED)
def pedir(data: schemas.PermisoIn, tareas: BackgroundTasks, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    validar_futuro(data)
    permiso = models.Permiso(user_id=user.id, **data.model_dump())
    permiso.motivo = permiso.motivo.strip()
    db.add(permiso)
    db.flush()  # para tener el id y ligarlo a los avisos
    avisar_aprobadores(db, tareas, user, f"pide permiso para el {describir(permiso)}.", permiso.id)
    db.commit()
    db.refresh(permiso)
    return permiso


@permisos.put("/{permiso_id}", response_model=schemas.PermisoOut)
def editar(permiso_id: int, data: schemas.PermisoIn, tareas: BackgroundTasks, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Solo el dueño y mientras está pendiente: cambiar uno ya revisado se saltaría la aprobación."""
    permiso = buscar(db, permiso_id)
    if permiso.user_id != user.id:
        raise services.error(403, "Solo puedes editar tus propios permisos.")
    if permiso.estado != "pendiente":
        raise services.error(409, "Ese permiso ya fue revisado y no se puede editar. Puedes eliminarlo y pedir otro.")
    validar_futuro(data)
    for field, value in data.model_dump().items():
        setattr(permiso, field, value)
    permiso.motivo = permiso.motivo.strip()
    resolver_avisos(db, permiso.id)
    avisar_aprobadores(db, tareas, user, f"cambió su permiso: ahora es para el {describir(permiso)}.", permiso.id)
    db.commit()
    db.refresh(permiso)
    return permiso


@permisos.delete("/{permiso_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar(permiso_id: int, tareas: BackgroundTasks, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """El dueño elimina los suyos (por ejemplo, si ya no lo necesita); el admin, cualquiera."""
    permiso = buscar(db, permiso_id)
    if permiso.user_id != user.id and not user.is_admin:
        raise services.error(403, "Solo puedes eliminar tus propios permisos.")
    resolver_avisos(db, permiso.id)
    if permiso.user_id == user.id:
        avisar_aprobadores(db, tareas, user, f"eliminó su permiso del {describir(permiso)}.")
    else:
        notificar(db, tareas, [permiso.user_id], f"{user.nombres} {user.apellidos} eliminó tu permiso del {describir(permiso)}.")
    db.delete(permiso)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@permisos.put("/{permiso_id}/revisar", response_model=schemas.PermisoOut)
def revisar(permiso_id: int, data: schemas.RevisarIn, tareas: BackgroundTasks, db: Session = Depends(get_db), admin: models.User = Depends(get_current_user)):
    permiso = buscar(db, permiso_id)
    if permiso.user_id == admin.id:
        raise services.error(403, "Tu propio permiso lo tiene que aprobar otra persona: un administrador, el Director Ejecutivo o el responsable de tu área.")
    if not puede_revisar(admin, permiso):
        raise services.error(403, "Solo un administrador, el Director Ejecutivo o el responsable del área puede aprobar este permiso.")
    if permiso.estado != "pendiente":
        raise services.error(409, "Ese permiso ya fue revisado.")
    permiso.estado = "aprobado" if data.aprobado else "rechazado"
    permiso.revisado_por = admin.id
    # Ya lo revisó un admin: a los demás admins tampoco les debe seguir saliendo
    resolver_avisos(db, permiso.id)
    notificar(db, tareas, [permiso.user_id], f"Tu permiso del {describir(permiso)} fue {permiso.estado} por {admin.nombres} {admin.apellidos}.", permiso.id)
    db.commit()
    db.refresh(permiso)
    return permiso


@notificaciones.get("", response_model=list[schemas.NotificacionOut])
def mis_notificaciones(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return db.scalars(
        select(models.Notificacion).where(models.Notificacion.user_id == user.id)
        .order_by(models.Notificacion.id.desc()).limit(30)
    ).all()


@notificaciones.post("/leidas", status_code=status.HTTP_204_NO_CONTENT)
def marcar_leidas(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.execute(update(models.Notificacion).where(
        models.Notificacion.user_id == user.id, models.Notificacion.leida.is_(False)
    ).values(leida=True))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@notificaciones.delete("/{notificacion_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_una(notificacion_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.execute(delete(models.Notificacion).where(
        models.Notificacion.id == notificacion_id, models.Notificacion.user_id == user.id
    ))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@notificaciones.delete("", status_code=status.HTTP_204_NO_CONTENT)
def borrar_todas(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.execute(delete(models.Notificacion).where(models.Notificacion.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _ultima_id(user_id: int) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.max(models.Notificacion.id)).where(models.Notificacion.user_id == user_id)) or 0


def _nuevas(user_id: int, desde: int) -> list[dict]:
    with SessionLocal() as db:
        filas = db.scalars(select(models.Notificacion).where(
            models.Notificacion.user_id == user_id, models.Notificacion.id > desde
        ).order_by(models.Notificacion.id)).all()
        return [schemas.NotificacionOut.model_validate(n).model_dump(mode="json") for n in filas]


@notificaciones.get("/stream")
async def stream(request: Request, token: str = Depends(oauth2_scheme)):
    """Canal abierto (SSE): el navegador recibe cada notificación apenas se crea, sin recargar.

    No usa get_db: una conexión a la base abierta por cada pantalla conectada agotaría el pool.
    shortcut: revisa la base cada 3 s por usuario conectado; pasar a LISTEN/NOTIFY de Postgres si hay cientos de conectados.
    """
    with SessionLocal() as db:
        user_id = usuario_del_token(token, db).id

    async def eventos():
        ultima = await asyncio.to_thread(_ultima_id, user_id)
        yield "retry: 5000\n\n"
        quietos = 0
        while not await request.is_disconnected():
            nuevas = await asyncio.to_thread(_nuevas, user_id, ultima)
            for n in nuevas:
                ultima = n["id"]
                yield f"data: {json.dumps(n)}\n\n"
            quietos = 0 if nuevas else quietos + 1
            # Latido cada ~30 s para que Cloudflare y nginx no corten la conexión por inactividad
            if quietos >= 10:
                quietos = 0
                yield ": latido\n\n"
            await asyncio.sleep(3)

    # X-Accel-Buffering: nginx entrega cada evento al momento en vez de juntarlos
    return StreamingResponse(eventos(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# Web Push
push_router = APIRouter(prefix="/api/push", tags=["Notificaciones"])


@push_router.get("/clave")
def clave_publica():
    """Llave pública que el navegador necesita para suscribirse; vacía si el servidor no tiene push configurado."""
    return {"clave": VAPID_PUBLIC_KEY or None}


@push_router.post("/suscripcion", status_code=status.HTTP_204_NO_CONTENT)
def suscribir(data: schemas.PushSubIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    # Un mismo navegador puede cambiar de usuario (equipo compartido): la suscripción queda con el último
    sub = db.scalar(select(models.PushSub).where(models.PushSub.endpoint == data.endpoint))
    if sub is None:
        sub = models.PushSub(endpoint=data.endpoint)
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth = user.id, data.p256dh, data.auth
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@push_router.post("/baja", status_code=status.HTTP_204_NO_CONTENT)
def dar_de_baja(data: schemas.PushSubOut, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Al cerrar sesión: este navegador deja de recibir los avisos de este usuario."""
    db.execute(delete(models.PushSub).where(models.PushSub.endpoint == data.endpoint, models.PushSub.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

import asyncio
import json
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app import models, permissions_pdf, push, schemas, services
from app.auth import get_current_user, oauth2_scheme, user_from_token
from app.config import VAPID_PUBLIC_KEY
from app.database import SessionLocal, get_db

permissions = APIRouter(prefix="/api/permisos", tags=["Permisos"])
notifications = APIRouter(prefix="/api/notificaciones", tags=["Notificaciones"])


def notify(db: Session, tasks: BackgroundTasks, user_ids, message: str, permission_id: int | None = None, attendance_id: int | None = None):
    # Hora local, como las marcaciones (el now() de la base puede estar en UTC)
    now = services.local_now()
    db.add_all(models.Notification(user_id=uid, mensaje=message, created_at=now, permiso_id=permission_id,
                                   biometrico_id=attendance_id) for uid in user_ids)
    # El push sale después de responder; si el endpoint falla antes del commit, no se envía
    tasks.add_task(push.send, list(user_ids), message)


def describe(p: models.Permission) -> str:
    day_text = p.fecha.strftime("%d/%m/%Y")
    if p.fecha_fin and p.fecha_fin != p.fecha:
        day_text += f" al {p.fecha_fin.strftime('%d/%m/%Y')}"
    if p.hora_desde:
        return f"{day_text} de {services.hhmm(p.hora_desde)} a {services.hhmm(p.hora_hasta)}"
    return f"{day_text} (día completo)"


@permissions.get("", response_model=list[schemas.PermissionOut])
def list_all(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    query = select(models.Permission).order_by(models.Permission.estado != "pendiente", models.Permission.fecha.desc()).limit(300)
    # El admin y el Director Ejecutivo ven todos; el responsable de un área, los suyos y los de su gente; el resto, solo los suyos
    visible = services.visible_user_ids(user)
    if visible is not None:
        query = query.where(models.Permission.user_id.in_(visible))
    # Sin el PDF firmado por quien lo pide es un borrador: solo lo ve su dueño
    query = query.where(or_(models.Permission.user_id == user.id, models.Permission.con_firma_solicitante.is_(True)))
    return db.scalars(query).all()


def validate_future(data: schemas.PermissionIn):
    now = services.local_now()
    # Solo a futuro: un día posterior, o una hora posterior de hoy
    if data.fecha < now.date() or (data.fecha == now.date() and (data.hora_desde is None or data.hora_desde <= now.time())):
        raise services.error(422, "El permiso debe ser para un día posterior o para una hora que todavía no llega.")


def resolve_notices(db: Session, permission_id: int):
    """El permiso ya se atendió (revisado, cambiado o eliminado): sus avisos dejan de salir como nuevos para todos."""
    db.execute(update(models.Notification).where(models.Notification.permiso_id == permission_id).values(leida=True))


def can_review(user: models.User, permission: models.Permission | models.Attendance) -> bool:
    """Aprueban los admins, el Director Ejecutivo y el responsable del área del que pide; nunca el propio.
    Sirve igual para un día sin timbrar."""
    area = permission.user.area
    return permission.user_id != user.id and (services.approves_all(user) or (area is not None and area.responsable_id == user.id))


def notify_approvers(db: Session, tasks: BackgroundTasks, user: models.User, message: str, permission_id: int | None = None,
                     attendance_id: int | None = None):
    responsable = user.area.responsable_id if user.area else None
    ids = db.scalars(select(models.User.id).outerjoin(models.Role, models.User.id_rol == models.Role.id).where(
        or_(models.User.is_admin.is_(True), models.Role.nivel == "ejecutivo", models.User.id == responsable),
        models.User.is_active.is_(True), models.User.id != user.id,
    )).all()
    notify(db, tasks, ids, f"{user.nombres} {user.apellidos} {message}", permission_id, attendance_id)


def find_permission(db: Session, permission_id: int) -> models.Permission:
    permission = db.get(models.Permission, permission_id)
    if permission is None:
        raise services.error(404, "No se encontró ese permiso")
    return permission


@permissions.post("", response_model=schemas.PermissionOut, status_code=status.HTTP_201_CREATED)
def request_permission(data: Annotated[schemas.PermissionIn, Form()],
                       db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Llena el formato oficial y genera el PDF para que el solicitante lo descargue y firme aparte."""
    validate_future(data)
    permission = models.Permission(user=user, **data.model_dump(), con_firma_solicitante=False)
    db.add(permission)
    db.flush()  # para tener el id y el nombre del archivo
    permission.documento = permissions_pdf.build_permission_pdf(permission)
    permission.documento_nombre = permissions_pdf.file_name(permission)
    db.commit()
    db.refresh(permission)
    return permission


@permissions.put("/{permission_id}/documento-firmado", response_model=schemas.PermissionOut)
def upload_signed_request(permission_id: int, archivo: UploadFile, tasks: BackgroundTasks,
                          db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """El solicitante sube el PDF generado ya firmado; recién ahí se avisa a quien debe autorizar."""
    permission = find_permission(db, permission_id)
    if permission.user_id != user.id:
        raise services.error(403, "Solo puedes subir el PDF firmado de tus propios permisos.")
    if permission.estado != "pendiente":
        raise services.error(409, "Ese permiso ya fue revisado y no se puede cambiar su PDF.")
    content = permissions_pdf.read_pdf(archivo)
    already_sent = permission.con_firma_solicitante
    permission.documento_firmado = content
    permission.documento_firmado_nombre = permissions_pdf.file_name(permission, "firmado_solicitante")
    permission.con_firma_solicitante = True
    if already_sent:
        resolve_notices(db, permission.id)
        notify_approvers(db, tasks, user, f"actualizó el PDF firmado de su permiso para el {describe(permission)}.", permission.id)
    else:
        notify_approvers(db, tasks, user, f"pide permiso para el {describe(permission)}.", permission.id)
    db.commit()
    db.refresh(permission)
    return permission


@permissions.put("/{permission_id}", response_model=schemas.PermissionOut)
def edit(permission_id: int, data: Annotated[schemas.PermissionIn, Form()],
         db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Solo el dueño y mientras está pendiente. Al cambiar los datos se regenera el PDF y hay que firmarlo de nuevo."""
    permission = find_permission(db, permission_id)
    if permission.user_id != user.id:
        raise services.error(403, "Solo puedes editar tus propios permisos.")
    if permission.estado != "pendiente":
        raise services.error(409, "Ese permiso ya fue revisado y no se puede editar. Puedes eliminarlo y pedir otro.")
    validate_future(data)
    for field, value in data.model_dump().items():
        setattr(permission, field, value)
    permission.documento = permissions_pdf.build_permission_pdf(permission)
    permission.documento_nombre = permissions_pdf.file_name(permission)
    # El PDF anterior y su firma ya no corresponden a los datos nuevos
    permission.documento_firmado = None
    permission.documento_firmado_nombre = None
    permission.con_firma_solicitante = False
    resolve_notices(db, permission.id)
    db.commit()
    db.refresh(permission)
    return permission


@permissions.delete("/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(permission_id: int, tasks: BackgroundTasks, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """El dueño elimina los suyos (por ejemplo, si ya no lo necesita); el admin, cualquiera."""
    permission = find_permission(db, permission_id)
    if permission.user_id != user.id and not user.is_admin:
        raise services.error(403, "Solo puedes eliminar tus propios permisos.")
    resolve_notices(db, permission.id)
    if permission.user_id == user.id:
        notify_approvers(db, tasks, user, f"eliminó su permiso del {describe(permission)}.")
    else:
        notify(db, tasks, [permission.user_id], f"{user.nombres} {user.apellidos} eliminó tu permiso del {describe(permission)}.")
    db.delete(permission)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@permissions.put("/{permission_id}/revisar", response_model=schemas.PermissionOut)
def review(permission_id: int, aprobado: Annotated[bool, Form()], tasks: BackgroundTasks, archivo: UploadFile | None = None,
           db: Session = Depends(get_db), admin: models.User = Depends(get_current_user)):
    """Para aprobar, quien autoriza descarga el PDF firmado por el solicitante, lo firma aparte y sube el PDF final.
    Para rechazar no hace falta archivo."""
    permission = find_permission(db, permission_id)
    if permission.user_id == admin.id:
        raise services.error(403, "Tu propio permiso lo tiene que aprobar otra persona: un administrador, el Director Ejecutivo o el responsable de tu área.")
    if not can_review(admin, permission):
        raise services.error(403, "Solo un administrador, el Director Ejecutivo o el responsable del área puede aprobar este permiso.")
    if permission.estado != "pendiente":
        raise services.error(409, "Ese permiso ya fue revisado.")
    if aprobado:
        if not permission.con_firma_solicitante:
            raise services.error(409, "Este permiso todavía no tiene el PDF firmado por quien lo solicita.")
        if archivo is None:
            raise services.error(422, "Para aprobar, sube el PDF firmado por quien autoriza.")
        content = permissions_pdf.read_pdf(archivo)
        permission.firmado = content
        permission.firmado_nombre = permissions_pdf.file_name(permission, "firmado")
        permission.con_firma_aprobador = True
    permission.estado = "aprobado" if aprobado else "rechazado"
    permission.revisado_por = admin.id
    # Ya lo revisó un admin: a los demás admins tampoco les debe seguir saliendo
    resolve_notices(db, permission.id)
    notify(db, tasks, [permission.user_id], f"Tu permiso del {describe(permission)} fue {permission.estado} por {admin.nombres} {admin.apellidos}.", permission.id)
    db.commit()
    db.refresh(permission)
    return permission


@permissions.get("/{permission_id}/{kind}")
def download(permission_id: int, kind: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """PDF generado, PDF firmado por quien solicita o PDF final firmado: los ven el dueño y quienes pueden aprobarlo."""
    if kind not in ("documento", "documento-firmado", "firmado"):
        raise services.error(404, "No existe ese archivo")
    permission = find_permission(db, permission_id)
    if permission.user_id != user.id and not can_review(user, permission):
        raise services.error(403, "No puedes ver los archivos de este permiso.")
    if kind == "documento":
        content = permission.documento
    elif kind == "documento-firmado":
        content = permission.documento_firmado
        # Compatibilidad con permisos de la versión anterior que llevaban la firma dentro del PDF generado
        if content is None and permission.con_firma_solicitante:
            content = permission.documento
    else:
        content = permission.firmado
    if content is None:
        raise services.error(404, "Este permiso no tiene ese PDF.")
    return Response(content, media_type="application/pdf")


@notifications.get("", response_model=list[schemas.NotificationOut])
def my_notifications(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return db.scalars(
        select(models.Notification).where(models.Notification.user_id == user.id)
        .order_by(models.Notification.id.desc()).limit(30)
    ).all()


@notifications.post("/leidas", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.execute(update(models.Notification).where(
        models.Notification.user_id == user.id, models.Notification.leida.is_(False)
    ).values(leida=True))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@notifications.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_one(notification_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.execute(delete(models.Notification).where(
        models.Notification.id == notification_id, models.Notification.user_id == user.id
    ))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@notifications.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_all(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    db.execute(delete(models.Notification).where(models.Notification.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _last_id(user_id: int) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.max(models.Notification.id)).where(models.Notification.user_id == user_id)) or 0


def _new_unread(user_id: int, desde: int) -> list[dict]:
    with SessionLocal() as db:
        rows = db.scalars(select(models.Notification).where(
            models.Notification.user_id == user_id, models.Notification.id > desde
        ).order_by(models.Notification.id)).all()
        return [schemas.NotificationOut.model_validate(n).model_dump(mode="json") for n in rows]


@notifications.get("/stream")
async def stream(request: Request, token: str = Depends(oauth2_scheme)):
    """Canal abierto (SSE): el navegador recibe cada notificación apenas se crea, sin recargar.

    No usa get_db: una conexión a la base abierta por cada pantalla conectada agotaría el pool.
    shortcut: revisa la base cada 3 s por usuario conectado; pasar a LISTEN/NOTIFY de Postgres si hay cientos de conectados.
    """
    with SessionLocal() as db:
        user_id = user_from_token(token, db).id

    async def events():
        last = await asyncio.to_thread(_last_id, user_id)
        yield "retry: 5000\n\n"
        idle = 0
        while not await request.is_disconnected():
            new_ones = await asyncio.to_thread(_new_unread, user_id, last)
            for n in new_ones:
                last = n["id"]
                yield f"data: {json.dumps(n)}\n\n"
            idle = 0 if new_ones else idle + 1
            # Latido cada ~30 s para que Cloudflare y nginx no corten la conexión por inactividad
            if idle >= 10:
                idle = 0
                yield ": latido\n\n"
            await asyncio.sleep(3)

    # X-Accel-Buffering: nginx entrega cada evento al momento en vez de juntarlos
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# Web Push
push_router = APIRouter(prefix="/api/push", tags=["Notificaciones"])


@push_router.get("/clave")
def vapid_public_key():
    """Llave pública que el navegador necesita para suscribirse; vacía si el servidor no tiene push configurado."""
    return {"clave": VAPID_PUBLIC_KEY or None}


@push_router.post("/suscripcion", status_code=status.HTTP_204_NO_CONTENT)
def subscribe(data: schemas.PushSubIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    # Un mismo navegador puede cambiar de usuario (equipo compartido): la suscripción queda con el último
    sub = db.scalar(select(models.PushSub).where(models.PushSub.endpoint == data.endpoint))
    if sub is None:
        sub = models.PushSub(endpoint=data.endpoint)
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth = user.id, data.p256dh, data.auth
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@push_router.post("/baja", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(data: schemas.PushSubOut, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """Al cerrar sesión: este navegador deja de recibir los avisos de este usuario."""
    db.execute(delete(models.PushSub).where(models.PushSub.endpoint == data.endpoint, models.PushSub.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""Envío de Web Push: el aviso llega al celular o PC aunque la app esté cerrada."""
import json
import logging

from pywebpush import WebPushException, webpush
from sqlalchemy import delete, select

from app import models
from app.config import VAPID_PRIVATE_KEY, VAPID_PUBLIC_KEY, VAPID_SUBJECT
from app.database import SessionLocal

log = logging.getLogger(__name__)


def activo() -> bool:
    return bool(VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY)


def enviar(user_ids: list[int], mensaje: str):
    """Corre en segundo plano después de responder, así un servicio de push lento no frena la app."""
    if not activo() or not user_ids:
        return
    with SessionLocal() as db:
        subs = db.scalars(select(models.PushSub).where(models.PushSub.user_id.in_(user_ids))).all()
        vencidas = []
        for sub in subs:
            try:
                webpush(
                    subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=json.dumps({"titulo": "Biométrico SAE", "cuerpo": mensaje, "url": "/permisos"}),
                    vapid_private_key=VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": VAPID_SUBJECT},
                    ttl=24 * 60 * 60,
                    timeout=10,
                )
            except WebPushException as e:
                # 404/410: el navegador anuló la suscripción (desinstaló, borró datos): se limpia
                if e.response is not None and e.response.status_code in (404, 410):
                    vencidas.append(sub.id)
                else:
                    log.warning("No se pudo enviar push a %s: %s", sub.user_id, e)
            except Exception as e:  # un fallo de red no debe tumbar el resto de envíos
                log.warning("No se pudo enviar push a %s: %s", sub.user_id, e)
        if vencidas:
            db.execute(delete(models.PushSub).where(models.PushSub.id.in_(vencidas)))
            db.commit()

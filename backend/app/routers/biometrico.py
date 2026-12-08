from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas, services
from app.auth import get_current_user
from app.database import get_db

router = APIRouter(prefix="/api/biometrico", tags=["Biométrico"])


@router.get("/hoy", response_model=schemas.Hoy)
def hoy(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    ahora = services.ahora_local()
    horario = services.horario_activo(db)
    reg = services.registro_del_dia(db, user.id, ahora)
    siguiente = services.siguiente_marca(reg, horario, ahora) if horario else None
    return {"ahora": ahora, "horario": horario, "registro": reg, "siguiente": siguiente}


@router.post("/timbrar", response_model=schemas.BiometricoOut)
def timbrar(data: schemas.TimbrarIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return services.timbrar(db, user, data.lugar, services.ahora_local())


@router.get("", response_model=list[schemas.BiometricoOut])
def listar(
    desde: date | None = None,
    hasta: date | None = None,
    user_id: int | None = None,
    id_area: int | None = None,
    limit: int = Query(default=500, le=2000),
    db: Session = Depends(get_db),
    current: models.User = Depends(get_current_user),
):
    query = select(models.Biometrico).join(models.User).order_by(models.Biometrico.fecha.desc(), models.User.apellidos)
    # Un empleado solo ve sus propias marcaciones
    if not current.is_admin:
        user_id = current.id
    if user_id:
        query = query.where(models.Biometrico.user_id == user_id)
    if id_area:
        query = query.where(models.User.id_area == id_area)
    if desde:
        query = query.where(models.Biometrico.fecha >= desde)
    if hasta:
        query = query.where(models.Biometrico.fecha <= hasta)
    return db.scalars(query.limit(limit)).all()

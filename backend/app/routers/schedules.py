from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import get_current_user, require_admin
from app.database import get_db

router = APIRouter(prefix="/api/horarios", tags=["Horarios"])


def save(db: Session, schedule: models.Schedule, data: schemas.ScheduleIn) -> models.Schedule:
    # Solo un horario activo: al activar uno se desactivan los demás
    if data.is_active:
        db.execute(update(models.Schedule).where(models.Schedule.id != schedule.id).values(is_active=False))
    for field, value in data.model_dump().items():
        setattr(schedule, field, value)
    db.commit()
    db.refresh(schedule)
    return schedule


@router.get("", response_model=list[schemas.ScheduleOut])
def list_all(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return db.scalars(select(models.Schedule).order_by(models.Schedule.is_active.desc(), models.Schedule.hora_ingreso)).all()


@router.post("", response_model=schemas.ScheduleOut, status_code=status.HTTP_201_CREATED)
def create(data: schemas.ScheduleIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    schedule = models.Schedule(**data.model_dump())
    db.add(schedule)
    db.flush()  # para tener el id antes de desactivar los demás
    return save(db, schedule, data)


@router.put("/{schedule_id}", response_model=schemas.ScheduleOut)
def edit(schedule_id: int, data: schemas.ScheduleIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    schedule = db.get(models.Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Horario no encontrado")
    return save(db, schedule, data)


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(schedule_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    schedule = db.get(models.Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Horario no encontrado")
    # Sin horario activo nadie podría timbrar
    if schedule.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "No se puede eliminar el horario activo. Activa otro primero.")
    db.delete(schedule)
    db.commit()

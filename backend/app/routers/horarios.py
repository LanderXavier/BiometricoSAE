from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import get_current_user, require_admin
from app.database import get_db

router = APIRouter(prefix="/api/horarios", tags=["Horarios"])


def guardar(db: Session, horario: models.Horario, data: schemas.HorarioIn) -> models.Horario:
    # Solo un horario activo: al activar uno se desactivan los demás
    if data.is_active:
        db.execute(update(models.Horario).where(models.Horario.id != horario.id).values(is_active=False))
    for field, value in data.model_dump().items():
        setattr(horario, field, value)
    db.commit()
    db.refresh(horario)
    return horario


@router.get("", response_model=list[schemas.HorarioOut])
def listar(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return db.scalars(select(models.Horario).order_by(models.Horario.is_active.desc(), models.Horario.hora_ingreso)).all()


@router.post("", response_model=schemas.HorarioOut, status_code=status.HTTP_201_CREATED)
def crear(data: schemas.HorarioIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    horario = models.Horario(**data.model_dump())
    db.add(horario)
    db.flush()  # para tener el id antes de desactivar los demás
    return guardar(db, horario, data)


@router.put("/{horario_id}", response_model=schemas.HorarioOut)
def editar(horario_id: int, data: schemas.HorarioIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    horario = db.get(models.Horario, horario_id)
    if horario is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Horario no encontrado")
    return guardar(db, horario, data)

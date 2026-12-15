"""Áreas y roles: mismo CRUD, solo cambian la tabla y los campos únicos.

No hay DELETE: un área o rol con empleados no se puede borrar sin perder historia, se desactiva.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import get_current_user, require_admin
from app.database import get_db


def catalog(prefix: str, tag: str, model, schema_in, schema_out, unique_fields: list[str], order_field: str, label: str, validate=None):
    router = APIRouter(prefix=prefix, tags=[tag])

    def check_unique(db: Session, data, exclude_id: int | None = None):
        query = select(model).where(or_(*[getattr(model, f).ilike(getattr(data, f)) for f in unique_fields]))
        if exclude_id:
            query = query.where(model.id != exclude_id)
        if db.scalar(query):
            raise HTTPException(status.HTTP_409_CONFLICT, f"Ya existe {label} con esos datos")

    @router.get("", response_model=list[schema_out])
    def list_all(db: Session = Depends(get_db), _=Depends(get_current_user)):
        return db.scalars(select(model).order_by(getattr(model, order_field))).all()

    @router.post("", response_model=schema_out, status_code=status.HTTP_201_CREATED)
    def create(data: schema_in, db: Session = Depends(get_db), _=Depends(require_admin)):
        check_unique(db, data)
        if validate:
            validate(db, data)
        item = model(**data.model_dump())
        db.add(item)
        db.commit()
        db.refresh(item)
        return item

    @router.put("/{item_id}", response_model=schema_out)
    def edit(item_id: int, data: schema_in, db: Session = Depends(get_db), _=Depends(require_admin)):
        item = db.get(model, item_id)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"No se encontró {label}")
        check_unique(db, data, exclude_id=item_id)
        if validate:
            validate(db, data)
        for field, value in data.model_dump().items():
            setattr(item, field, value)
        db.commit()
        db.refresh(item)
        return item

    return router


def check_manager(db: Session, data: schemas.AreaIn):
    if data.responsable_id is None:
        return
    user = db.get(models.User, data.responsable_id)
    if user is None or not user.is_active:
        raise HTTPException(422, "El responsable debe ser un empleado activo")
    if user.rol is None or user.rol.nivel != "jefatura":
        raise HTTPException(422, "El responsable debe tener un cargo de jefatura (director de área o responsable de unidad)")


areas = catalog("/api/areas", "Áreas", models.Area, schemas.AreaIn, schemas.AreaOut, ["nombre", "iniciales"], "nombre", "un área",
                 validate=check_manager)
roles = catalog("/api/roles", "Roles", models.Role, schemas.RoleIn, schemas.RoleOut, ["role_name"], "role_name", "un rol")

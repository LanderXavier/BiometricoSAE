from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app import models, schemas, services
from app.auth import get_current_user, hash_password, require_admin, revoke_all_refresh_tokens
from app.database import get_db

router = APIRouter(prefix="/api/users", tags=["Empleados"])


def check_unique(db: Session, username: str | None, email: str | None, exclude_id: int | None = None):
    query = select(models.User).where(or_(func.lower(models.User.username) == (username or "").lower(), models.User.email == email))
    if exclude_id:
        query = query.where(models.User.id != exclude_id)
    if db.scalar(query):
        raise HTTPException(status.HTTP_409_CONFLICT, "El usuario o el correo ya están registrados")


def check_active(db: Session, model, item_id: int | None, label: str):
    """El área y el rol deben existir y estar activos para asignarse a un empleado."""
    if item_id is None:
        return
    item = db.get(model, item_id)
    if item is None or not item.is_active:
        raise HTTPException(422, f"El {label} seleccionado no existe o está inactivo")


@router.get("", response_model=list[schemas.UserOut])
def list_users(
    q: str | None = None,
    id_area: int | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    query = select(models.User).order_by(models.User.apellidos, models.User.nombres)
    if q:
        term = f"%{q}%"
        query = query.where(or_(
            models.User.nombres.ilike(term), models.User.apellidos.ilike(term),
            models.User.username.ilike(term), models.User.email.ilike(term),
        ))
    if id_area:
        query = query.where(models.User.id_area == id_area)
    return db.scalars(query).all()


@router.get("/{user_id}", response_model=schemas.UserOut)
def get_user(user_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empleado no encontrado")
    return user


@router.post("", response_model=schemas.UserOut, status_code=status.HTTP_201_CREATED)
def create_user(data: schemas.UserCreate, db: Session = Depends(get_db), _=Depends(require_admin)):
    check_unique(db, None, data.email)
    check_active(db, models.Area, data.id_area, "área")
    check_active(db, models.Role, data.id_rol, "rol")
    fields = data.model_dump(exclude={"password"})
    user = models.User(**fields, password_hash=hash_password(data.password))
    # El usuario de ingreso lo arma el sistema: NombreApellido_AREA
    user.username = services.username_for(db, user)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.put("/{user_id}", response_model=schemas.UserOut)
def update_user(
    user_id: int,
    data: schemas.UserUpdate,
    db: Session = Depends(get_db),
    current: models.User = Depends(require_admin),
):
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empleado no encontrado")
    if data.email:
        check_unique(db, None, data.email, exclude_id=user_id)
    check_active(db, models.Area, data.id_area, "área")
    check_active(db, models.Role, data.id_rol, "rol")
    # Evita que el admin se quite a sí mismo el acceso y deje el sistema sin administrador
    if user.id == current.id and (data.is_admin is False or data.is_active is False):
        raise HTTPException(status.HTTP_409_CONFLICT, "No puedes quitarte tu propio acceso de administrador ni desactivarte")

    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "password" in changes:
        user.password_hash = hash_password(changes.pop("password"))
    for field, value in changes.items():
        setattr(user, field, value)

    services.refresh_usernames(db, [user])

    # Si cambia la contraseña o se desactiva, se cierran sus sesiones abiertas
    if data.password or data.is_active is False:
        revoke_all_refresh_tokens(db, user.id)

    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(user_id: int, db: Session = Depends(get_db), current: models.User = Depends(require_admin)):
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empleado no encontrado")
    if user.id == current.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "No puedes eliminarte a ti mismo")
    # Las marcaciones son el registro de asistencia: no se borran; el empleado se desactiva
    if db.scalar(select(func.count()).where(models.Attendance.user_id == user_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Tiene marcaciones registradas: desactívalo para conservar su historial.")
    db.execute(update(models.Permission).where(models.Permission.revisado_por == user_id).values(revisado_por=None))
    db.execute(update(models.Area).where(models.Area.responsable_id == user_id).values(responsable_id=None))
    db.execute(delete(models.Permission).where(models.Permission.user_id == user_id))
    db.delete(user)
    db.commit()

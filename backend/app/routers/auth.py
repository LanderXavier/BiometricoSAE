from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import (
    REFRESH_COOKIE,
    create_refresh_token,
    create_token,
    delete_refresh_cookie,
    get_current_user,
    hash_password,
    hash_token,
    revoke_all_refresh_tokens,
    set_refresh_cookie,
    utcnow,
    verify_password,
)
from app.database import get_db

REFRESH_REUSE_GRACE = timedelta(seconds=30)

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


def session_expired(detail: str = "La sesión expiró. Inicia sesión de nuevo.") -> JSONResponse:
    # Se devuelve la respuesta directamente para poder borrar la cookie en el mismo 401
    response = JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": detail})
    delete_refresh_cookie(response)
    return response


@router.post("/login", response_model=schemas.Token)
def login(response: Response, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Sin distinguir mayúsculas: LanderLopez_DAC o landerlopez_dac
    user = db.scalar(select(models.User).where(func.lower(models.User.username) == form.username.strip().lower()))
    # Mismo mensaje en ambos casos para no revelar si el usuario existe
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario o contraseña incorrectos")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="El usuario está desactivado")

    refresh_token = create_refresh_token(db, user.id)
    db.commit()
    set_refresh_cookie(response, refresh_token)
    return {"access_token": create_token(user.id)}


@router.post("/refresh", response_model=schemas.Token)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_token = request.cookies.get(REFRESH_COOKIE)
    if not raw_token:
        return session_expired("No hay una sesión activa")

    saved = db.scalar(select(models.RefreshToken).where(models.RefreshToken.token_hash == hash_token(raw_token)))
    if saved is None:
        return session_expired()

    # Un token ya usado no deberia volver a llegar: puede que lo hayan robado.
    # Por seguridad se cierran todas las sesiones de ese usuario.
    # Excepcion: si se roto hace segundos es una carrera legitima (dos pestanas a la vez,
    # o la respuesta con la cookie nueva se perdio en la red), no un robo.
    just_rotated = saved.revoked_at is not None and utcnow() - saved.revoked_at < REFRESH_REUSE_GRACE
    if saved.revoked_at is not None and not just_rotated:
        revoke_all_refresh_tokens(db, saved.user_id)
        db.commit()
        return session_expired("Tu sesión se cerró por seguridad. Inicia sesión de nuevo.")

    user = db.get(models.User, saved.user_id)
    if saved.expires_at < utcnow() or user is None or not user.is_active:
        return session_expired()

    # Rotacion: el token usado se revoca y se entrega uno nuevo
    saved.revoked_at = saved.revoked_at or utcnow()
    new_refresh_token = create_refresh_token(db, user.id)
    db.commit()
    set_refresh_cookie(response, new_refresh_token)
    return {"access_token": create_token(user.id)}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_token = request.cookies.get(REFRESH_COOKIE)
    if raw_token:
        saved = db.scalar(select(models.RefreshToken).where(models.RefreshToken.token_hash == hash_token(raw_token)))
        if saved and saved.revoked_at is None:
            saved.revoked_at = utcnow()
            db.commit()
    delete_refresh_cookie(response)


@router.get("/me", response_model=schemas.UserOut)
def me(user: models.User = Depends(get_current_user)):
    return user


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    data: schemas.PasswordIn, response: Response,
    db: Session = Depends(get_db), user: models.User = Depends(get_current_user),
):
    """Cada usuario cambia su propia contraseña. Se cierran sus otras sesiones; esta sigue abierta."""
    if not verify_password(data.actual, user.password_hash):
        raise HTTPException(status_code=422, detail="La contraseña actual no es correcta")
    user.password_hash = hash_password(data.nueva)
    revoke_all_refresh_tokens(db, user.id)
    set_refresh_cookie(response, create_refresh_token(db, user.id))
    db.commit()

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import update
from sqlalchemy.orm import Session

from app import models
from app.config import COOKIE_SECURE, JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET, REFRESH_TOKEN_DAYS
from app.database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

REFRESH_COOKIE = "refresh_token"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def utcnow() -> datetime:
    # Las fechas se guardan en UTC sin zona horaria
    return datetime.now(timezone.utc).replace(tzinfo=None)


def create_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expire}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_refresh_token(db: Session, user_id: int) -> str:
    """Crea un refresh token aleatorio y guarda solo su hash."""
    token = secrets.token_urlsafe(48)
    db.add(models.RefreshToken(
        user_id=user_id,
        token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(days=REFRESH_TOKEN_DAYS),
    ))
    return token


def revoke_all_refresh_tokens(db: Session, user_id: int):
    db.execute(
        update(models.RefreshToken)
        .where(models.RefreshToken.user_id == user_id, models.RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def set_refresh_cookie(response: Response, token: str):
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        httponly=True,  # JavaScript no la puede leer
        secure=COOKIE_SECURE,
        samesite="strict",  # el navegador no la envia desde otros sitios (protege de CSRF)
        max_age=REFRESH_TOKEN_DAYS * 24 * 60 * 60,
        path="/api/auth",  # solo viaja a las rutas de autenticacion
    )


def delete_refresh_cookie(response: Response):
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth", httponly=True, secure=COOKIE_SECURE, samesite="strict")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> models.User:
    return usuario_del_token(token, db)


def usuario_del_token(token: str, db: Session) -> models.User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sesión inválida o expirada",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise credentials_error

    user = db.get(models.User, user_id)
    if user is None or not user.is_active:
        raise credentials_error
    return user


def require_admin(user: models.User = Depends(get_current_user)) -> models.User:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo un administrador puede hacer esto")
    return user

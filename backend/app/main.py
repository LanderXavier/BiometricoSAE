from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app import models
from app.auth import hash_password
from app.config import ADMIN_PASSWORD, ADMIN_USERNAME, CORS_ORIGINS
from app.database import SessionLocal
from app.routers import auth, attendance, catalogs, schedules, permissions, users


def create_first_admin():
    """Crea el admin inicial solo si no hay ningun usuario."""
    with SessionLocal() as db:
        if db.scalar(select(models.User).limit(1)) or not ADMIN_PASSWORD:
            return
        db.add(models.User(
            username=ADMIN_USERNAME,
            nombres="Administrador",
            apellidos="del sistema",
            email=f"{ADMIN_USERNAME}@example.com",
            is_admin=True,
            password_hash=hash_password(ADMIN_PASSWORD),
        ))
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_first_admin()
    yield


app = FastAPI(title="Biométrico SAE", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,  # necesario para enviar la cookie del refresh token
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(catalogs.areas)
app.include_router(catalogs.roles)
app.include_router(schedules.router)
app.include_router(attendance.router)
app.include_router(permissions.permissions)
app.include_router(permissions.notifications)
app.include_router(permissions.push_router)

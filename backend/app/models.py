from datetime import date, datetime, time

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Time, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Area(Base):
    __tablename__ = "areas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    iniciales: Mapped[str] = mapped_column(String(10), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Rol(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    role_name: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombres: Mapped[str] = mapped_column(String(80))
    apellidos: Mapped[str] = mapped_column(String(80))
    fecha_nac: Mapped[date | None] = mapped_column(Date)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    contacto: Mapped[str] = mapped_column(String(30), default="")
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    id_area: Mapped[int | None] = mapped_column(ForeignKey("areas.id"))
    id_rol: Mapped[int | None] = mapped_column(ForeignKey("roles.id"))
    # Permiso para administrar datos maestros; el cargo va en id_rol
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    area: Mapped[Area | None] = relationship()
    rol: Mapped[Rol | None] = relationship()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Se guarda el hash, nunca el token, por si alguien lee la base de datos
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Horario(Base):
    __tablename__ = "horarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    hora_ingreso: Mapped[time] = mapped_column(Time)
    almuerzo: Mapped[time] = mapped_column(Time)
    regreso_almuerzo: Mapped[time] = mapped_column(Time)
    salida: Mapped[time] = mapped_column(Time)
    minutos_almuerzo: Mapped[int] = mapped_column(Integer, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)


class Biometrico(Base):
    __tablename__ = "biometrico"
    __table_args__ = (UniqueConstraint("user_id", "fecha"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    fecha: Mapped[date] = mapped_column(Date)
    lugar: Mapped[str] = mapped_column(String(10))
    ingreso: Mapped[datetime] = mapped_column(DateTime)
    almuerzo: Mapped[datetime | None] = mapped_column(DateTime)
    regreso_almuerzo: Mapped[datetime | None] = mapped_column(DateTime)
    salida: Mapped[datetime | None] = mapped_column(DateTime)
    atraso: Mapped[bool] = mapped_column(Boolean, default=False)
    exceso_almuerzo: Mapped[bool] = mapped_column(Boolean, default=False)
    # El sistema cerró la jornada porque el empleado no marcó la salida a tiempo
    salida_automatica: Mapped[bool] = mapped_column(Boolean, default=False)
    # Respuesta del empleado a esa salida automática: None, sin_extra, pendiente (pidió horas extra), resuelto
    aviso_estado: Mapped[str | None] = mapped_column(String(10))
    aviso_nota: Mapped[str | None] = mapped_column(String(300))

    user: Mapped[User] = relationship()

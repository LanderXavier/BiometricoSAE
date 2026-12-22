from datetime import date, datetime, time

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, Time, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import ACTIVITIES_SINCE
from app.database import Base


class Area(Base):
    __tablename__ = "areas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    iniciales: Mapped[str] = mapped_column(String(10), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Jefe del área (director o responsable de unidad): aprueba los permisos de su gente junto con los admins
    responsable_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    responsable: Mapped["User | None"] = relationship(foreign_keys=[responsable_id])


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    role_name: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Nivel en la jerarquía: ejecutivo (aprueba permisos de todos), jefatura (puede ser responsable de un área), operativo
    nivel: Mapped[str] = mapped_column(String(10), default="operativo")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombres: Mapped[str] = mapped_column(String(80))
    apellidos: Mapped[str] = mapped_column(String(80))
    fecha_nac: Mapped[date | None] = mapped_column(Date)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    contacto: Mapped[str] = mapped_column(String(30), default="")
    # Datos que salen en el formato oficial de permisos; el admin los puede completar
    cedula: Mapped[str] = mapped_column(String(20), default="")
    cargo: Mapped[str] = mapped_column(String(150), default="")
    direccion: Mapped[str] = mapped_column(String(200), default="")
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    id_area: Mapped[int | None] = mapped_column(ForeignKey("areas.id"))
    id_rol: Mapped[int | None] = mapped_column(ForeignKey("roles.id"))
    # Permiso para administrar datos maestros; el cargo va en id_rol
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    area: Mapped[Area | None] = relationship(foreign_keys=[id_area])
    rol: Mapped[Role | None] = relationship()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Se guarda el hash, nunca el token, por si alguien lee la base de datos
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Schedule(Base):
    __tablename__ = "horarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    hora_ingreso: Mapped[time] = mapped_column(Time)
    almuerzo: Mapped[time] = mapped_column(Time)
    regreso_almuerzo: Mapped[time] = mapped_column(Time)
    salida: Mapped[time] = mapped_column(Time)
    minutos_almuerzo: Mapped[int] = mapped_column(Integer, default=30)
    # Minutos de gracia: con 5, quien timbra hasta las 08:05 no queda con atraso
    minutos_tolerancia: Mapped[int] = mapped_column(Integer, default=5)
    # Minutos después de la salida en que el sistema cierra la jornada de quien no marcó
    minutos_cierre: Mapped[int] = mapped_column(Integer, default=5)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)


class Attendance(Base):
    __tablename__ = "biometrico"
    __table_args__ = (UniqueConstraint("user_id", "fecha"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    fecha: Mapped[date] = mapped_column(Date)
    lugar: Mapped[str] = mapped_column(String(10))
    # Vacío en un día sin timbrar
    ingreso: Mapped[datetime | None] = mapped_column(DateTime)
    almuerzo: Mapped[datetime | None] = mapped_column(DateTime)
    regreso_almuerzo: Mapped[datetime | None] = mapped_column(DateTime)
    salida: Mapped[datetime | None] = mapped_column(DateTime)
    atraso: Mapped[bool] = mapped_column(Boolean, default=False)
    exceso_almuerzo: Mapped[bool] = mapped_column(Boolean, default=False)
    # El sistema cerró la jornada porque el empleado no marcó la salida a tiempo
    salida_automatica: Mapped[bool] = mapped_column(Boolean, default=False)
    regreso_automatico: Mapped[bool] = mapped_column(Boolean, default=False)
    # Día que no se pudo timbrar (accidente, enfermedad…): el empleado lo registra después con sus
    # actividades y lo aprueba su jefe o un admin, como un permiso
    sin_timbrar: Mapped[bool] = mapped_column(Boolean, default=False)
    estado: Mapped[str | None] = mapped_column(String(12))  # por_aprobar, aprobado, rechazado (solo sin timbrar)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    revisor: Mapped[User | None] = relationship(foreign_keys=[revisado_por])
    actividades: Mapped[list["Activity"]] = relationship(cascade="all, delete-orphan", order_by="Activity.id")

    @property
    def actividades_pendientes(self) -> bool:
        """Jornada cerrada sin actividades: no queda confirmada hasta que las registre."""
        return self.salida is not None and not self.actividades and self.fecha >= ACTIVITIES_SINCE


class Activity(Base):
    """Lo que hizo el empleado en la jornada; se registra al marcar la salida."""
    __tablename__ = "actividades"

    id: Mapped[int] = mapped_column(primary_key=True)
    biometrico_id: Mapped[int] = mapped_column(ForeignKey("biometrico.id", ondelete="CASCADE"))
    descripcion: Mapped[str] = mapped_column(String(300))
    horas: Mapped[float] = mapped_column(Numeric(4, 2, asdecimal=False))
    productos_entregados: Mapped[int | None] = mapped_column(Integer)
    anexos: Mapped[str | None] = mapped_column(String(300))


class Permission(Base):
    __tablename__ = "permisos"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # Datos del formato oficial F DATH08 R06
    cedula: Mapped[str | None] = mapped_column(String(20))
    cargo: Mapped[str | None] = mapped_column(String(150))
    direccion: Mapped[str | None] = mapped_column(String(200))
    fecha: Mapped[date] = mapped_column(Date)
    fecha_fin: Mapped[date | None] = mapped_column(Date)
    # Sin horas es el día completo (permisos viejos)
    hora_desde: Mapped[time | None] = mapped_column(Time)
    hora_hasta: Mapped[time | None] = mapped_column(Time)
    tipo_permiso: Mapped[str | None] = mapped_column(String(30))
    motivo: Mapped[str] = mapped_column(String(300))
    observaciones: Mapped[str | None] = mapped_column(String(500))
    estado: Mapped[str] = mapped_column(String(10), default="pendiente")  # pendiente, aprobado, rechazado
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # PDF generado con los datos; PDF firmado que sube quien solicita; PDF final que sube quien autoriza.
    # deferred: la lista de permisos no carga los archivos, solo sus nombres
    documento: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    documento_nombre: Mapped[str | None] = mapped_column(String(200))
    documento_firmado: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    documento_firmado_nombre: Mapped[str | None] = mapped_column(String(200))
    firmado: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    firmado_nombre: Mapped[str | None] = mapped_column(String(200))
    # Firma en pantalla de la versión anterior: se conserva la columna para no borrar datos históricos
    firma_solicitante: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    firma_aprobador: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    con_firma_solicitante: Mapped[bool] = mapped_column(Boolean, default=False)
    con_firma_aprobador: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    revisor: Mapped[User | None] = relationship(foreign_keys=[revisado_por])


class PushSub(Base):
    """Un navegador (celular o PC) que aceptó recibir avisos aunque la app esté cerrada."""
    __tablename__ = "push_subs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Notification(Base):
    __tablename__ = "notificaciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mensaje: Mapped[str] = mapped_column(String(300))
    leida: Mapped[bool] = mapped_column(Boolean, default=False)
    # Permiso del que trata: al revisarlo, cambiarlo o eliminarlo, sus avisos se marcan como leídos
    permiso_id: Mapped[int | None] = mapped_column(ForeignKey("permisos.id", ondelete="SET NULL"))
    # Aviso de actividades pendientes de esa jornada
    biometrico_id: Mapped[int | None] = mapped_column(ForeignKey("biometrico.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

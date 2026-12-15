from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

Lugar = Literal["oficina", "domicilio"]
Marca = Literal["ingreso", "almuerzo", "regreso_almuerzo", "salida"]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# Áreas y roles
class AreaIn(BaseModel):
    nombre: str = Field(min_length=3, max_length=120)
    iniciales: str = Field(min_length=2, max_length=10, pattern=r"^[A-Za-z]+$")
    is_active: bool = True
    responsable_id: int | None = None


class Persona(BaseModel):
    """Nombre corto, sin área, para no anidar área -> responsable -> área sin fin."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombres: str
    apellidos: str


class AreaOut(AreaIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    responsable: Persona | None = None


class RolIn(BaseModel):
    role_name: str = Field(min_length=3, max_length=120)
    is_active: bool = True
    nivel: Literal["ejecutivo", "jefatura", "operativo"] = "operativo"


class RolOut(RolIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


# Empleados
class UserCreate(BaseModel):
    nombres: str = Field(min_length=2, max_length=80)
    apellidos: str = Field(min_length=2, max_length=80)
    fecha_nac: date | None = None
    email: EmailStr
    contacto: str = Field(default="", max_length=30, pattern=r"^[0-9+ ]*$")
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.]+$")
    password: str = Field(min_length=8, max_length=72)
    id_area: int
    id_rol: int
    is_admin: bool = False


class UserUpdate(BaseModel):
    nombres: str | None = Field(default=None, min_length=2, max_length=80)
    apellidos: str | None = Field(default=None, min_length=2, max_length=80)
    fecha_nac: date | None = None
    email: EmailStr | None = None
    contacto: str | None = Field(default=None, max_length=30, pattern=r"^[0-9+ ]*$")
    password: str | None = Field(default=None, min_length=8, max_length=72)
    id_area: int | None = None
    id_rol: int | None = None
    is_admin: bool | None = None
    is_active: bool | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombres: str
    apellidos: str
    fecha_nac: date | None
    email: str
    contacto: str
    username: str
    id_area: int | None
    id_rol: int | None
    area: AreaOut | None
    rol: RolOut | None
    is_admin: bool
    is_active: bool


# Horarios
class HorarioIn(BaseModel):
    hora_ingreso: time
    almuerzo: time
    regreso_almuerzo: time
    salida: time
    minutos_almuerzo: int = Field(default=30, ge=1, le=240)
    minutos_tolerancia: int = Field(default=5, ge=0, le=120)
    minutos_cierre: int = Field(default=5, ge=0, le=240)
    is_active: bool = False

    @model_validator(mode="after")
    def check_order(self):
        if not (self.hora_ingreso < self.almuerzo < self.regreso_almuerzo < self.salida):
            raise ValueError("Las horas deben ir en orden: ingreso, almuerzo, regreso de almuerzo y salida")
        return self


class HorarioOut(HorarioIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


# Biométrico
class TimbrarIn(BaseModel):
    lugar: Lugar = "oficina"


class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombres: str
    apellidos: str
    area: AreaOut | None


class BiometricoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha: date
    lugar: str
    ingreso: datetime
    almuerzo: datetime | None
    regreso_almuerzo: datetime | None
    salida: datetime | None
    atraso: bool
    exceso_almuerzo: bool
    salida_automatica: bool
    user: UserBrief


class Hoy(BaseModel):
    ahora: datetime
    horario: HorarioOut | None
    registro: BiometricoOut | None
    # Marca que registrará el próximo timbrado; None si la jornada ya está completa
    siguiente: Marca | None


class SalidaIn(BaseModel):
    salida: time


class Dashboard(BaseModel):
    ahora: datetime
    horario: HorarioOut | None
    empleados_activos: int
    registros: list[BiometricoOut]
    sin_ingreso: list[UserBrief]
    permisos_pendientes: int


class PasswordIn(BaseModel):
    actual: str
    nueva: str = Field(min_length=8, max_length=72)


# Permisos y notificaciones
class PermisoIn(BaseModel):
    fecha: date
    hora_desde: time | None = None
    hora_hasta: time | None = None
    motivo: str = Field(min_length=3, max_length=300)

    @model_validator(mode="after")
    def check_horas(self):
        if (self.hora_desde is None) != (self.hora_hasta is None):
            raise ValueError("Indica las dos horas, o ninguna para pedir el día completo")
        if self.hora_desde and self.hora_desde >= self.hora_hasta:
            raise ValueError("La hora de fin debe ser después de la hora de inicio")
        return self


class PermisoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha: date
    hora_desde: time | None
    hora_hasta: time | None
    motivo: str
    estado: str
    created_at: datetime
    user: UserBrief
    revisor: UserBrief | None


class RevisarIn(BaseModel):
    aprobado: bool


class PushSubIn(BaseModel):
    endpoint: str = Field(max_length=1000, pattern=r"^https://")
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushSubOut(BaseModel):
    endpoint: str


class NotificacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mensaje: str
    leida: bool
    created_at: datetime

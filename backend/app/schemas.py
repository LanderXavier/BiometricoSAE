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


class AreaOut(AreaIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class RolIn(BaseModel):
    role_name: str = Field(min_length=3, max_length=120)
    is_active: bool = True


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
    aviso_estado: str | None
    aviso_nota: str | None
    user: UserBrief


class Hoy(BaseModel):
    ahora: datetime
    horario: HorarioOut | None
    registro: BiometricoOut | None
    # Marca que registrará el próximo timbrado; None si la jornada ya está completa
    siguiente: Marca | None
    # Última salida que el sistema cerró solo y que el empleado aún no respondió o sigue pendiente
    olvido: BiometricoOut | None


class AvisoIn(BaseModel):
    horas_extra: bool
    nota: str = Field(default="", max_length=300)


class SalidaIn(BaseModel):
    salida: time


class Dashboard(BaseModel):
    ahora: datetime
    horario: HorarioOut | None
    empleados_activos: int
    registros: list[BiometricoOut]
    sin_ingreso: list[UserBrief]
    avisos: list[BiometricoOut]


class PasswordIn(BaseModel):
    actual: str
    nueva: str = Field(min_length=8, max_length=72)

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

Place = Literal["oficina", "domicilio"]
Mark = Literal["ingreso", "almuerzo", "regreso_almuerzo", "salida"]
TipoPermiso = Literal[
    "citas_medicas", "reposos_medicos", "calamidad_domestica", "asuntos_oficiales",
    "vacaciones_planificadas", "anticipo_vacaciones", "permiso_personal",
]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# Áreas y roles
class AreaIn(BaseModel):
    nombre: str = Field(min_length=3, max_length=120)
    iniciales: str = Field(min_length=2, max_length=10, pattern=r"^[A-Za-z]+$")
    is_active: bool = True
    responsable_id: int | None = None


class PersonBrief(BaseModel):
    """Nombre corto, sin área, para no anidar área -> responsable -> área sin fin."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombres: str
    apellidos: str


class AreaOut(AreaIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    responsable: PersonBrief | None = None


class RoleIn(BaseModel):
    role_name: str = Field(min_length=3, max_length=120)
    is_active: bool = True
    nivel: Literal["ejecutivo", "jefatura", "operativo"] = "operativo"


class RoleOut(RoleIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


# Empleados
class UserCreate(BaseModel):
    nombres: str = Field(min_length=2, max_length=80)
    apellidos: str = Field(min_length=2, max_length=80)
    fecha_nac: date | None = None
    email: EmailStr
    contacto: str = Field(default="", max_length=30, pattern=r"^[0-9+ ]*$")
    cedula: str = Field(default="", max_length=20, pattern=r"^[0-9]*$")
    cargo: str = Field(default="", max_length=150)
    direccion: str = Field(default="", max_length=200)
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
    cedula: str | None = Field(default=None, max_length=20, pattern=r"^[0-9]*$")
    cargo: str | None = Field(default=None, max_length=150)
    direccion: str | None = Field(default=None, max_length=200)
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
    cedula: str = ""
    cargo: str = ""
    direccion: str = ""
    username: str
    id_area: int | None
    id_rol: int | None
    area: AreaOut | None
    rol: RoleOut | None
    is_admin: bool
    is_active: bool


# Horarios
class ScheduleIn(BaseModel):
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


class ScheduleOut(ScheduleIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


# Biométrico
class ActivityIn(BaseModel):
    descripcion: str = Field(min_length=3, max_length=300)
    horas: float = Field(gt=0, le=8)
    productos_entregados: int | None = Field(default=None, ge=0)
    anexos: str | None = Field(default=None, max_length=300)

    @field_validator("anexos")
    @classmethod
    def clean_annexes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ActivityOut(ActivityIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class PunchIn(BaseModel):
    lugar: Place = "oficina"
    # Solo se usan al marcar la salida
    actividades: list[ActivityIn] = []


class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombres: str
    apellidos: str
    area: AreaOut | None


class AttendanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha: date
    lugar: str
    ingreso: datetime | None
    almuerzo: datetime | None
    regreso_almuerzo: datetime | None
    salida: datetime | None
    atraso: bool
    exceso_almuerzo: bool
    salida_automatica: bool
    regreso_automatico: bool = False
    user: UserBrief
    actividades: list[ActivityOut] = []
    actividades_pendientes: bool = False
    sin_timbrar: bool = False
    estado: str | None = None
    revisor: UserBrief | None = None


class PendingDay(BaseModel):
    registro: AttendanceOut
    horas_actividades: float


class ActivitiesIn(BaseModel):
    actividades: list[ActivityIn]


class MissedDayIn(ActivitiesIn):
    fecha: date
    lugar: Place = "domicilio"


class ReviewIn(BaseModel):
    aprobado: bool


class Today(BaseModel):
    ahora: datetime
    horario: ScheduleOut | None
    registro: AttendanceOut | None
    # Marca que registrará el próximo timbrado; None si la jornada ya está completa
    siguiente: Mark | None
    # Horas que puede repartir en actividades hoy: la jornada menos las horas de permiso aprobado
    horas_actividades: float
    # Jornadas que se cerraron sin actividades (por ejemplo, salida automática de ayer)
    pendientes: list[PendingDay] = []


class ClockOutIn(BaseModel):
    salida: time


class Dashboard(BaseModel):
    ahora: datetime
    horario: ScheduleOut | None
    empleados_activos: int
    registros: list[AttendanceOut]
    sin_ingreso: list[UserBrief]
    permisos_pendientes: int


class PasswordIn(BaseModel):
    actual: str
    nueva: str = Field(min_length=8, max_length=72)


# Permisos y notificaciones
class PermissionIn(BaseModel):
    cedula: str = Field(min_length=6, max_length=20, pattern=r"^[0-9]+$")
    cargo: str = Field(min_length=2, max_length=150)
    direccion: str = Field(min_length=2, max_length=200)
    fecha: date
    fecha_fin: date
    hora_desde: time
    hora_hasta: time
    tipo_permiso: TipoPermiso
    motivo: str = Field(min_length=3, max_length=300)
    observaciones: str | None = Field(default=None, max_length=500)

    @field_validator("cedula", "cargo", "direccion", "motivo", "observaciones", mode="before")
    @classmethod
    def clean_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_form(self):
        if not self.observaciones:
            self.observaciones = None
        if self.fecha_fin < self.fecha:
            raise ValueError("La fecha de fin no puede ser anterior a la fecha de inicio")
        if self.hora_desde >= self.hora_hasta:
            raise ValueError("La hora de fin debe ser después de la hora de inicio")
        return self


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cedula: str | None
    cargo: str | None
    direccion: str | None
    fecha: date
    fecha_fin: date | None
    hora_desde: time | None
    hora_hasta: time | None
    tipo_permiso: str | None
    motivo: str
    observaciones: str | None
    estado: str
    created_at: datetime
    user: UserBrief
    revisor: UserBrief | None
    documento_nombre: str | None
    documento_firmado_nombre: str | None = None
    firmado_nombre: str | None
    con_firma_solicitante: bool = False
    con_firma_aprobador: bool = False


class PushSubIn(BaseModel):
    endpoint: str = Field(max_length=1000, pattern=r"^https://")
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushSubOut(BaseModel):
    endpoint: str


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mensaje: str
    leida: bool
    created_at: datetime
    biometrico_id: int | None = None

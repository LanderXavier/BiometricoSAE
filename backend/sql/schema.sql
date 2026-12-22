-- Biométrico SAE: datos maestros (áreas, roles, empleados, horarios) y marcaciones.

CREATE TABLE IF NOT EXISTS areas (
    id        SERIAL PRIMARY KEY,
    nombre    VARCHAR(120) NOT NULL UNIQUE,
    iniciales VARCHAR(10)  NOT NULL UNIQUE,
    is_active BOOLEAN      NOT NULL DEFAULT TRUE
);

-- Cargo del empleado (no confundir con el permiso de administrador, que es users.is_admin)
CREATE TABLE IF NOT EXISTS roles (
    id        SERIAL PRIMARY KEY,
    role_name VARCHAR(120) NOT NULL UNIQUE,
    is_active BOOLEAN      NOT NULL DEFAULT TRUE
);

-- Empleados. Área y rol son opcionales solo para el admin inicial; la API los exige al registrar.
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    nombres       VARCHAR(80)  NOT NULL,
    apellidos     VARCHAR(80)  NOT NULL,
    fecha_nac     DATE,
    email         VARCHAR(120) NOT NULL UNIQUE,
    contacto      VARCHAR(30)  NOT NULL DEFAULT '',
    cedula        VARCHAR(20)  NOT NULL DEFAULT '',
    cargo         VARCHAR(150) NOT NULL DEFAULT '',
    direccion     VARCHAR(200) NOT NULL DEFAULT '',
    username      VARCHAR(50)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    id_area       INTEGER REFERENCES areas(id),
    id_rol        INTEGER REFERENCES roles(id),
    is_admin      BOOLEAN      NOT NULL DEFAULT FALSE,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP    NOT NULL DEFAULT NOW()
);

-- Datos del empleado que salen en el formato oficial de permisos
ALTER TABLE users ADD COLUMN IF NOT EXISTS cedula VARCHAR(20) NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS cargo VARCHAR(150) NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS direccion VARCHAR(200) NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS refresh_tokens (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMP   NOT NULL,
    revoked_at TIMESTAMP,
    created_at TIMESTAMP   NOT NULL DEFAULT NOW()
);

-- Solo un horario está activo a la vez (lo garantiza la API)
CREATE TABLE IF NOT EXISTS horarios (
    id                SERIAL PRIMARY KEY,
    hora_ingreso      TIME    NOT NULL,
    almuerzo          TIME    NOT NULL,
    regreso_almuerzo  TIME    NOT NULL,
    salida            TIME    NOT NULL,
    minutos_almuerzo  INTEGER NOT NULL DEFAULT 30 CHECK (minutos_almuerzo > 0),
    is_active         BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (hora_ingreso < almuerzo AND almuerzo < regreso_almuerzo AND regreso_almuerzo < salida)
);

-- Una fila por empleado y día. Las horas son locales (America/Guayaquil) y las pone el servidor.
CREATE TABLE IF NOT EXISTS biometrico (
    id               SERIAL PRIMARY KEY,
    user_id          INTEGER     NOT NULL REFERENCES users(id),
    fecha            DATE        NOT NULL,
    lugar            VARCHAR(10) NOT NULL CHECK (lugar IN ('oficina', 'domicilio')),
    ingreso          TIMESTAMP   NOT NULL,
    almuerzo         TIMESTAMP,
    regreso_almuerzo TIMESTAMP,
    salida           TIMESTAMP,
    atraso           BOOLEAN     NOT NULL DEFAULT FALSE,
    exceso_almuerzo  BOOLEAN     NOT NULL DEFAULT FALSE,
    UNIQUE (user_id, fecha)
);

CREATE INDEX IF NOT EXISTS idx_biometrico_fecha ON biometrico(fecha);

-- Cambios posteriores (IF NOT EXISTS: se puede volver a correr en una base existente)
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS salida_automatica BOOLEAN NOT NULL DEFAULT FALSE;
-- Regreso del almuerzo que puso el sistema porque el empleado no lo marcó
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS regreso_automatico BOOLEAN NOT NULL DEFAULT FALSE;
-- Actividades del día: se registran al marcar la salida (mínimo una, hasta 8 h menos las horas de permiso)
CREATE TABLE IF NOT EXISTS actividades (
    id                   SERIAL PRIMARY KEY,
    biometrico_id        INTEGER NOT NULL REFERENCES biometrico(id) ON DELETE CASCADE,
    descripcion          VARCHAR(300) NOT NULL,
    horas                NUMERIC(4,2) NOT NULL CHECK (horas > 0 AND horas <= 8),
    productos_entregados INTEGER CHECK (productos_entregados IS NULL OR productos_entregados >= 0),
    anexos               VARCHAR(300)
);
CREATE INDEX IF NOT EXISTS idx_actividades_biometrico ON actividades(biometrico_id);
-- Productos entregados y anexos verificables de cada actividad (opcionales)
ALTER TABLE actividades ADD COLUMN IF NOT EXISTS productos_entregados INTEGER;
ALTER TABLE actividades ADD COLUMN IF NOT EXISTS anexos VARCHAR(300);
-- aviso_estado y aviso_nota (horas extra) ya no se usan; se dejan en bases viejas para no borrar datos
ALTER TABLE horarios ADD COLUMN IF NOT EXISTS minutos_tolerancia INTEGER NOT NULL DEFAULT 5 CHECK (minutos_tolerancia >= 0);
ALTER TABLE horarios ADD COLUMN IF NOT EXISTS minutos_cierre INTEGER NOT NULL DEFAULT 5 CHECK (minutos_cierre >= 0);

-- Permisos: sin horas es el día completo. Los aprueba cualquier administrador menos el que lo pidió.
CREATE TABLE IF NOT EXISTS permisos (
    id             SERIAL PRIMARY KEY,
    user_id        INTEGER      NOT NULL REFERENCES users(id),
    cedula         VARCHAR(20),
    cargo          VARCHAR(150),
    direccion      VARCHAR(200),
    fecha          DATE         NOT NULL,
    fecha_fin      DATE,
    hora_desde     TIME,
    hora_hasta     TIME,
    tipo_permiso   VARCHAR(30),
    motivo         VARCHAR(300) NOT NULL,
    observaciones  VARCHAR(500),
    estado         VARCHAR(10)  NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'aprobado', 'rechazado')),
    revisado_por   INTEGER REFERENCES users(id),
    created_at     TIMESTAMP    NOT NULL DEFAULT NOW(),
    CHECK (hora_desde IS NULL AND hora_hasta IS NULL OR hora_desde < hora_hasta)
);

CREATE TABLE IF NOT EXISTS notificaciones (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mensaje    VARCHAR(300) NOT NULL,
    leida      BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notificaciones_user ON notificaciones(user_id, leida);
-- Aviso ligado a su permiso: al atenderlo, deja de salir como nuevo para todos los admins
ALTER TABLE notificaciones ADD COLUMN IF NOT EXISTS permiso_id INTEGER REFERENCES permisos(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_notificaciones_permiso ON notificaciones(permiso_id);
-- Aviso de actividades pendientes de una jornada
ALTER TABLE notificaciones ADD COLUMN IF NOT EXISTS biometrico_id INTEGER REFERENCES biometrico(id) ON DELETE CASCADE;
-- Jefe de cada área: aprueba los permisos de su gente junto con los administradores
ALTER TABLE areas ADD COLUMN IF NOT EXISTS responsable_id INTEGER REFERENCES users(id) ON DELETE SET NULL;
-- Nivel del cargo en la jerarquía: ejecutivo (aprueba permisos de todos), jefatura (puede ser responsable de un
-- área), operativo. Los valores iniciales salen del nombre del cargo; después los cambia el admin en Roles.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'roles' AND column_name = 'nivel') THEN
        ALTER TABLE roles ADD COLUMN nivel VARCHAR(10) NOT NULL DEFAULT 'operativo'
            CHECK (nivel IN ('ejecutivo', 'jefatura', 'operativo'));
        UPDATE roles SET nivel = 'jefatura' WHERE role_name IN ('Director de área', 'Responsable de unidad');
        UPDATE roles SET nivel = 'ejecutivo' WHERE role_name = 'Director Ejecutivo';
    END IF;
END $$;
ALTER TABLE roles DROP COLUMN IF EXISTS es_jefatura;
-- Día sin timbrar: el empleado lo registra después y lo aprueba su jefe o un admin
ALTER TABLE biometrico ALTER COLUMN ingreso DROP NOT NULL;
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS sin_timbrar BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS estado VARCHAR(12) CHECK (estado IN ('por_aprobar', 'aprobado', 'rechazado'));
ALTER TABLE biometrico ALTER COLUMN estado TYPE VARCHAR(12);
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS revisado_por INTEGER REFERENCES users(id);
-- PDF del permiso: formato generado, firmado por quien solicita y final firmado por quien autoriza
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS documento BYTEA;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS documento_nombre VARCHAR(200);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS documento_firmado BYTEA;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS documento_firmado_nombre VARCHAR(200);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS firmado BYTEA;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS firmado_nombre VARCHAR(200);
-- Formato oficial F DATH08 R06: datos del formulario y firmas de solicitante/autorizador
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS cedula VARCHAR(20);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS cargo VARCHAR(150);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS direccion VARCHAR(200);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS fecha_fin DATE;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS tipo_permiso VARCHAR(30);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS observaciones VARCHAR(500);
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS firma_solicitante BYTEA;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS firma_aprobador BYTEA;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS con_firma_solicitante BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE permisos ADD COLUMN IF NOT EXISTS con_firma_aprobador BOOLEAN NOT NULL DEFAULT FALSE;

-- Navegadores suscritos a Web Push (avisos con la app cerrada). Uno por navegador; se borra al cerrar sesión.
CREATE TABLE IF NOT EXISTS push_subs (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint   VARCHAR(1000) NOT NULL UNIQUE,
    p256dh     VARCHAR(200)  NOT NULL,
    auth       VARCHAR(100)  NOT NULL,
    created_at TIMESTAMP     NOT NULL DEFAULT NOW()
);

-- Datos iniciales
INSERT INTO areas (nombre, iniciales) VALUES
    ('Dirección de Acreditación en Inspección', 'DAI'),
    ('Dirección de Acreditación en Laboratorios', 'DAL'),
    ('Dirección de Acreditación en Certificación', 'DAC')
ON CONFLICT DO NOTHING;

-- Cargos según la jerarquía del SAE: Director Ejecutivo > directores y responsables de área > técnicos y gestores
INSERT INTO roles (role_name) VALUES
    ('Gestor técnico de expediente'), ('Director de área'),
    ('Director Ejecutivo'), ('Responsable de unidad'), ('Técnico')
ON CONFLICT DO NOTHING;

INSERT INTO horarios (hora_ingreso, almuerzo, regreso_almuerzo, salida, minutos_almuerzo, is_active)
SELECT '08:00', '13:00', '14:00', '17:00', 30, TRUE
WHERE NOT EXISTS (SELECT 1 FROM horarios);

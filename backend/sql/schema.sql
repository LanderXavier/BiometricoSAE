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
    username      VARCHAR(50)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    id_area       INTEGER REFERENCES areas(id),
    id_rol        INTEGER REFERENCES roles(id),
    is_admin      BOOLEAN      NOT NULL DEFAULT FALSE,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP    NOT NULL DEFAULT NOW()
);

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

-- Salida automática y avisos de horas extra (ADD IF NOT EXISTS: se puede volver a correr en una base existente)
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS salida_automatica BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS aviso_estado VARCHAR(10)
    CHECK (aviso_estado IN ('sin_extra', 'pendiente', 'resuelto'));
ALTER TABLE biometrico ADD COLUMN IF NOT EXISTS aviso_nota VARCHAR(300);

-- Datos iniciales
INSERT INTO areas (nombre, iniciales) VALUES
    ('Dirección de Acreditación en Inspección', 'DAI'),
    ('Dirección de Acreditación en Laboratorios', 'DAL'),
    ('Dirección de Acreditación en Certificación', 'DAC')
ON CONFLICT DO NOTHING;

INSERT INTO roles (role_name) VALUES ('Gestor técnico de expediente'), ('Director de área')
ON CONFLICT DO NOTHING;

INSERT INTO horarios (hora_ingreso, almuerzo, regreso_almuerzo, salida, minutos_almuerzo, is_active)
SELECT '08:00', '13:00', '14:00', '17:00', 30, TRUE
WHERE NOT EXISTS (SELECT 1 FROM horarios);

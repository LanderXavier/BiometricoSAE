# Biométrico SAE

Timbrador web para registrar la asistencia de los empleados del SAE: ingreso, salida a almuerzo,
regreso de almuerzo y salida, validados contra un horario configurable. Incluye los datos maestros
(áreas, roles, empleados y horarios) que administra un usuario administrador.

Construido sobre la base del proyecto `teorico` (FastAPI + PostgreSQL + React), del que reutiliza
el inicio de sesión con JWT y refresh token, Docker, el diseño y los tests.

---

## 1. Cómo levantarlo

Requisitos: Docker con Docker Compose.

```bash
cp .env.example .env          # y cambia JWT_SECRET y ADMIN_PASSWORD
docker compose up -d --build
```

| Qué | Dónde |
|-----|-------|
| Aplicación | http://localhost:8080 |
| API y Swagger | http://localhost:8000/docs |
| PostgreSQL | localhost:5432, base `biometrico` |

Al arrancar por primera vez:

- `backend/sql/schema.sql` crea las tablas y carga los datos iniciales: las 3 áreas (DAI, DAL, DAC),
  los 2 roles y un horario activo de 08:00 a 17:00, con almuerzo de 13:00 a 14:00 y máximo 30 minutos.
- El backend crea el administrador con `ADMIN_USERNAME` / `ADMIN_PASSWORD` del `.env`.

Para empezar de cero (**borra todos los datos**): `docker compose down -v && docker compose up -d --build`.

### Variables de entorno (`.env`)

| Variable | Para qué | Por defecto |
|----------|----------|-------------|
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | Credenciales de la base | `sae` / `cambiar_esto` |
| `JWT_SECRET` | Firma de los tokens. **Obligatoria**. Genera una con `openssl rand -hex 32` | |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Admin inicial (solo si la tabla `users` está vacía) | `admin` |
| `TIMEZONE` | Zona horaria de las marcaciones | `America/Guayaquil` |
| `APP_PORT` | Puerto de la aplicación | `8080` |

### Avisos con la app cerrada (Web Push)

Necesitan un par de llaves VAPID en el `.env` (sin ellas la app funciona igual, pero los avisos solo llegan con la página abierta):

```bash
docker compose exec backend python scripts/vapid.py >> .env   # o backend/.venv/bin/python backend/scripts/vapid.py
docker compose up -d backend
```

No cambies las llaves después: los dispositivos ya suscritos dejarían de recibir avisos y tendrían que activarlos de nuevo.
En iPhone el push solo funciona si la app se agrega a la pantalla de inicio (Compartir → Agregar a inicio, iOS 16.4+).

### Desarrollo sin Docker

```bash
docker compose up -d db                            # solo la base
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && .venv/bin/uvicorn app.main:app --reload
# Para generar el PDF de permisos fuera de Docker hace falta LibreOffice:
# sudo apt install libreoffice-calc fonts-crosextra-carlito fonts-crosextra-caladea fonts-liberation
cd frontend && npm ci && npm run dev               # http://localhost:5173 (redirige /api al backend)
```

---

## 2. Qué hace cada usuario

| Pantalla | Empleado | Administrador |
|----------|:--------:|:-------------:|
| **Timbrar**: reloj, lugar (oficina o domicilio) y botón con la siguiente marca | ✓ | ✓ |
| **Mis registros / Registros**: historial con filtro por fechas | solo los suyos | todos, con filtro por área y empleado |
| **Permisos**: llenar el formato oficial F DATH08 R06, descargar el PDF, firmarlo aparte y subirlo | ✓ (el responsable de un área aprueba y sube los de su gente) | además aprueba, o rechaza los de todos |
| **Notificaciones** (campana arriba a la izquierda): llegan al instante sin recargar; se borran una por una o todas | ✓ | ✓ |
| **Avisos en el celular** con la app cerrada (Web Push): botón "Activar en este dispositivo" en la campana | ✓ | ✓ |
| **Empleados**: registrar, editar, desactivar | | ✓ |
| **Horarios**: registrar, editar, elegir el activo | | ✓ |
| **Áreas** y **Roles**: registrar, editar, activar o desactivar | | ✓ |

Los formularios se abren en un panel lateral (se cierra con Esc). Si se abre el enlace directo,
se muestra como página completa.

---

## 3. Reglas del biométrico

Cada empleado tiene **un registro por día** con cuatro marcas que se llenan en orden.
**La hora la pone el servidor** en la zona `TIMEZONE`, nunca el navegador, para que nadie pueda
timbrar cambiando el reloj de su equipo.

| Marca | Regla | Si no se cumple |
|-------|-------|-----------------|
| Ingreso | Se guarda el lugar (oficina o domicilio). Hasta `hora_ingreso` + `minutos_tolerancia` (5 por defecto: 08:05) es a tiempo | Se registra igual, marcado como **atraso** |
| Salida a almuerzo | Desde `almuerzo` | Se rechaza: "El almuerzo se puede marcar desde las 13:00" |
| Regreso de almuerzo | Antes de `regreso_almuerzo` y sin pasar de `minutos_almuerzo` (30) desde la salida a almorzar | Se registra igual, marcado como **exceso** de almuerzo |
| Salida | Desde `salida`. No hay horas extra: si no la marca, pasados `minutos_cierre` (5 por defecto) el sistema la registra a la hora de `salida` como **automática** | Se rechaza: "La salida se puede marcar desde las 17:00" |
| Quinta marca | | Se rechaza: "Ya registraste tu salida de hoy" |
| Sin horario activo | | Se rechaza y se pide al admin que configure uno |

Dos decisiones que conviene confirmar con quien pidió el sistema:

1. **El atraso y el exceso de almuerzo se registran, no se bloquean.** Si se bloqueara el regreso de almuerzo,
   el empleado no podría marcar después la salida. Cambiarlo es una línea en `backend/app/services.py`.
2. **Si no salió a almorzar** y ya pasó la hora de fin de almuerzo, la siguiente marca es directamente la salida.

Solo hay **un horario activo**: al activar uno se desactivan los demás.

**Permisos**: se llena el mismo formato oficial F DATH08 R06 con cédula, cargo, dirección o unidad, fecha y hora de
inicio y fin, tipo de permiso (citas médicas, reposos, calamidad doméstica, asuntos oficiales, vacaciones, anticipo o
permiso personal), descripción y observaciones. Al guardar, el servidor llena la plantilla
`backend/templates/Plantilla_Formato_Permiso_F_DATH08_R06.xlsx` y genera el PDF de la solicitud. El solicitante descarga
ese PDF, lo firma con su propio programa o dispositivo y sube el PDF ya firmado; hasta entonces el permiso queda como
borrador visible solo para él y no se avisa a nadie. Al subir el PDF firmado se notifica a los administradores y al
**responsable del área** del empleado (se elige al crear o editar el área). Quien autoriza descarga ese PDF con la firma
del solicitante, lo firma aparte y sube el PDF final para aprobar; el archivo con ambas firmas queda guardado en el
permiso. Solo se pide para un día posterior o una hora que todavía no llega. Cualquiera de los autorizadores puede
aprobar o rechazar, nunca el que lo pidió, y el empleado recibe la respuesta en sus notificaciones. El responsable ve en
Permisos los de su gente. Los datos de cédula, cargo y dirección también se guardan en el perfil del empleado para
precargar el formulario. Cada rol tiene un **nivel**: `ejecutivo` (Director Ejecutivo: aprueba los permisos de
todas las áreas), `jefatura` (directores y responsables de unidad: los únicos que pueden ser responsables de un área) y
`operativo` (técnicos y gestores).

**Usuario de ingreso**: lo arma el sistema con el primer nombre y el primer apellido en minúsculas
(Lánder López → `lander.lopez`; si se repite, `lander.lopez2`). No depende del área, así no cambia si la persona
se mueve; solo se actualiza si cambia el nombre. Al ingresar no importan las mayúsculas. La cuenta `admin` del sistema conserva
su usuario.

**Actividades**: al marcar la salida cada empleado registra lo que hizo (mínimo una actividad; entre todas, hasta 8 h
menos las horas de permiso aprobado de ese día). Cada actividad admite, opcionalmente, el número de productos
entregados y los anexos verificables, que se pasan al reporte mensual. Si la salida se marcó sola, la jornada queda **pendiente**: le llega
un aviso y en Timbrar le aparece el formulario para completarla. No necesitan aprobación. En **Actividades** el admin
y el Director Ejecutivo ven las de todos, el responsable las de su área y el resto las suyas. Un administrador no puede
corregir sus propias marcaciones, y la cuenta `admin` del sistema no timbra.

**Reporte mensual**: en Actividades se elige el mes y se descarga un Excel con la plantilla `Plantilla_Reporte_Mensual.xlsx`
(`backend/templates/Plantilla_Reporte_Mensual.xlsx`): una fila por actividad, agrupadas por semana y día, con el nombre del servidor,
su jefe inmediato (responsable del área) y la fecha de entrega. El admin, el Director Ejecutivo y el responsable del
área pueden elegir a cualquier empleado visible; el resto descarga el suyo.

**Eliminar**: empleados, horarios, áreas y roles se eliminan desde su formulario de edición, solo si no tienen datos
ligados (un área o rol sin empleados, un horario que no es el activo, un empleado sin marcaciones). Si los tienen, se
desactivan para conservar el historial. Un permiso aprobado todavía no cambia las reglas del timbrado (por ejemplo, no quita el atraso).

**Base existente**: `schema.sql` solo corre al crear el volumen. Para aplicar estos cambios sin borrar datos:
`docker compose exec -T db psql -U sae -d biometrico < backend/sql/schema.sql`.

---

## 4. Modelo de datos

```
areas ──┐                      horarios (solo 1 activo)
        ├──< users >──< biometrico (1 por empleado y día)
roles ──┘
```

| Tabla | Campos principales |
|-------|-------------------|
| `areas` | `nombre`, `iniciales` (DAI, DAL), `responsable_id` (jefe que aprueba permisos), `is_active` |
| `roles` | `role_name` (Gestor técnico de expediente, Director de área), `is_active` |
| `users` | `nombres`, `apellidos`, `fecha_nac`, `email`, `contacto`, `cedula`, `cargo`, `direccion`, `username`, `password_hash`, `id_area`, `id_rol`, `is_admin`, `is_active` |
| `horarios` | `hora_ingreso`, `almuerzo`, `regreso_almuerzo`, `salida`, `minutos_almuerzo`, `minutos_tolerancia`, `minutos_cierre`, `is_active` |
| `biometrico` | `user_id`, `fecha`, `lugar`, `ingreso`, `almuerzo`, `regreso_almuerzo`, `salida`, `atraso`, `exceso_almuerzo`, `salida_automatica` |
| `permisos` | `user_id`, `cedula`, `cargo`, `direccion`, `fecha`/`fecha_fin`, `hora_desde`/`hora_hasta`, `tipo_permiso`, `motivo`, `observaciones`, `estado`, `revisado_por`, PDFs `documento`/`documento_firmado`/`firmado` |
| `notificaciones` | `user_id`, `mensaje`, `leida` |

- **Rol** es el cargo del empleado. El permiso para administrar es otro campo, `users.is_admin`, para que
  un cargo no dé acceso por sí solo.
- Las áreas, roles y empleados **no se borran**: se desactivan, para no perder el historial de marcaciones.
  Un área o rol inactivo no se puede asignar a un empleado nuevo. Un empleado inactivo no puede iniciar sesión.
- Las contraseñas se guardan con bcrypt.

---

## 5. API

Todas las rutas, menos el login, piden `Authorization: Bearer <token>`. La documentación interactiva
está en `/docs`.

| Método | Ruta | Quién | Qué hace |
|--------|------|-------|----------|
| POST | `/api/auth/login` | todos | Inicia sesión (form `username`, `password`) |
| POST | `/api/auth/refresh` · `/logout` | todos | Renueva o cierra la sesión (cookie httpOnly) |
| GET | `/api/auth/me` | todos | Usuario actual con su área y rol |
| GET | `/api/biometrico/hoy` | todos | Hora del servidor, horario activo, registro de hoy y siguiente marca |
| POST | `/api/biometrico/timbrar` | todos | Registra la siguiente marca. Body: `{"lugar": "oficina" \| "domicilio"}` |
| GET | `/api/biometrico?desde&hasta&user_id&id_area` | todos | Historial. El empleado solo recibe el suyo |
| GET | `/api/biometrico/actividades?desde&hasta` | todos | Jornadas con actividades o pendientes, según lo que pueda ver cada quien |
| GET | `/api/biometrico/usuarios-actividades` | todos | Empleados cuyos reportes puede descargar quien consulta |
| GET | `/api/biometrico/reporte-mensual?mes&user_id` | todos | Reporte mensual de actividades en Excel (`mes=AAAA-MM`) |
| GET · POST · PUT | `/api/areas`, `/api/roles`, `/api/horarios` | GET todos, el resto admin | Datos maestros |
| GET · POST · PUT | `/api/users` | admin | Empleados |

---

## 6. Estructura

```
backend/
  sql/schema.sql            tablas y datos iniciales (nombres de tablas y columnas en español)
  app/models.py             tablas en SQLAlchemy
  app/schemas.py            validación de entrada y salida (Pydantic)
  app/services.py           reglas del biométrico (timbrar, siguiente marca)
  app/reports.py            llena Plantilla_Reporte_Mensual.xlsx con las actividades del mes
  app/permissions_pdf.py    llena el formato oficial de permisos y convierte a PDF con LibreOffice
  app/push.py               Web Push
  templates/Plantilla_Reporte_Mensual.xlsx  formato oficial del reporte mensual
  templates/Plantilla_Formato_Permiso_F_DATH08_R06.xlsx  formato oficial de permisos (hoja ELECTRONICO)
  app/routers/              auth, users, catalogs (áreas y roles), schedules, attendance, permissions (+ notificaciones)
  tests/test_api.py         tests con SQLite en memoria
frontend/src/
  pages/Punch.jsx           pantalla principal (timbrar)
  pages/Records.jsx         historial
  pages/Permissions.jsx, PermissionForm.jsx
  pages/Users.jsx, UserForm.jsx, Schedules.jsx, ScheduleForm.jsx
  pages/Catalog.jsx         áreas y roles (misma pantalla, distinta configuración)
  components/NotificationsBell.jsx  campana, alerta y avisos en vivo
  components/FilePicker.jsx       selector de PDF firmado
  index.css                 diseño
```

El código (variables, funciones, archivos) está en inglés; la base de datos, la API y los textos de pantalla
siguen en español.

---

## 7. Tests

```bash
cd backend && .venv/bin/pytest -q
```

Cubren: login, permisos de empleado contra admin, áreas duplicadas, empleado con área inactiva, orden de las
horas del horario, un solo horario activo, jornada completa, atraso, almuerzo antes de hora, regreso a los
31 minutos, salida antes de hora, quinta marca, salir sin almorzar, que el empleado solo vea lo suyo y que el
generador del permiso llene la hoja oficial y devuelva un PDF de una página.

---

## 8. Diseño

Se mantiene el diseño del proyecto `teorico` para que las dos herramientas del SAE se sientan de la misma casa.

- **Lectura:** herramienta interna de asistencia para servidores públicos, estilo institucional sobrio.
  Diales: ENERGY 1 / RHYTHM 2 / MOTION 1 (sin animaciones, salvo el panel lateral).
- **Color:** azul petróleo (institucional) más ocre como único acento. El ocre marca la siguiente marca del día,
  el subrayado de los títulos y las etiquetas de atraso o exceso.
- **Tipografía:** Public Sans, pensada para interfaces de servicio público. Números tabulares en horas y fechas.
- **Punto focal:** en Timbrar, el reloj grande y un solo botón que dice qué se va a registrar.
- **Accesibilidad:** contraste AA, foco visible, objetivos táctiles de 44 px, etiquetas en todos los campos y
  tablas que en el móvil pasan a tarjetas con su etiqueta.

---

## 9. Fuera de esta entrega

Lector de huella o hardware real, geolocalización para comprobar "domicilio", reportes en PDF,
feriados, justificación de atrasos, horarios distintos por empleado y corrección manual de marcaciones.

## Pendiente antes de producción

Estado actual: versión de prueba en el servidor `debian-lander` (`~/biometrico`, puerto 8090).

- [x] Backend (8000) y Postgres (5432) sin publicar fuera del servidor (`docker-compose.override.yml` solo en el servidor).
- [x] Contraseñas propias del servidor en su `.env` (`JWT_SECRET`, `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`).
- [ ] `COOKIE_SECURE=true` cuando se entre solo por HTTPS (está en `false` para poder probar por la red local en http).
- [ ] `CORS_ORIGINS` con la dirección pública definitiva (hoy `https://biometrico.kolibits.com`).
- [x] Hostname público en el túnel de Cloudflare: `biometrico.kolibits.com` → `http://localhost:8090`.
- [ ] En este `docker-compose.yml` local, 5432 y 8000 siguen abiertos a la red: limitarlos a `127.0.0.1` o quitarlos.

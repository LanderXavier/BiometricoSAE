from datetime import date
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "")
JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"
# El token de acceso dura poco; la sesion se mantiene con el refresh token
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "15"))
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))
# En produccion (HTTPS) debe ser true para que la cookie solo viaje cifrada
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
# Origenes del frontend que pueden llamar a la API, separados por coma
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
# Desde este día las jornadas cerradas piden actividades (las anteriores no las tienen)
ACTIVITIES_SINCE = date.fromisoformat(os.getenv("ACTIVITIES_SINCE", "2026-12-15"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
# Zona horaria de las marcaciones: la hora la pone el servidor, no el navegador
TIMEZONE = os.getenv("TIMEZONE", "America/Guayaquil")
# Solo para probar en local: el reloj del sistema se queda fijo en esta hora de hoy (ej. 17:00). En producción va vacío
HORA_PRUEBA = os.getenv("HORA_PRUEBA", "")
# Web Push: sin estas llaves los avisos solo llegan con la app abierta. Se generan con scripts/vapid.py
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
# Contacto que piden los servicios de push (Google, Apple, Mozilla) por si hay abuso: un mailto: o la URL del sitio
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "https://biometrico.kolibits.com")

if not DATABASE_URL or not JWT_SECRET:
    raise RuntimeError("Faltan DATABASE_URL o JWT_SECRET. Copia .env.example a .env y completalo.")

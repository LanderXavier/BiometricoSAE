import axios from 'axios'

// El token de acceso vive solo en memoria (no en localStorage) para que un script
// inyectado no pueda leerlo de ahi. Se pierde al recargar y se recupera con el refresh token.
let accessToken = null

export function setAccessToken(token) {
  accessToken = token
}

// Para las peticiones que no pasan por axios (el canal de notificaciones en vivo)
export function getAccessToken() {
  return accessToken
}

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api',
  withCredentials: true, // envia la cookie httpOnly del refresh token
})

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`
  return config
})

// El refresh token se puede usar una sola vez (rota en cada uso), asi que si varias
// peticiones fallan al mismo tiempo, todas esperan la misma renovacion.
let refreshPromise = null

export function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = api.post('/auth/refresh')
      .then((res) => {
        accessToken = res.data.access_token
        return accessToken
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

const AUTH_ROUTES = ['/auth/login', '/auth/refresh', '/auth/logout']

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const canRetry = error.response?.status === 401 && original && !original._retry && !AUTH_ROUTES.includes(original.url)

    // Token de acceso vencido: se pide uno nuevo y se repite la peticion una vez
    if (canRetry) {
      original._retry = true
      try {
        await refreshAccessToken()
        return api(original)
      } catch {
        accessToken = null
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  },
)

// Convierte el error de FastAPI en un texto que se pueda mostrar
export function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg.replace('Value error, ', '')).join('. ')
  if (!error.response) return 'No se pudo conectar con el servidor. Revisa que el backend esté encendido.'
  return 'Ocurrió un error inesperado. Intenta de nuevo.'
}

// El servidor envía fechas y horas locales (America/Guayaquil) sin zona: se muestran tal cual
export function formatDate(value) {
  if (!value) return ''
  const [y, m, d] = value.slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}

// "2026-12-09T08:01:00" o "08:01:00" -> "08:01"
export function formatTime(value) {
  if (!value) return ''
  return value.includes('T') ? value.slice(11, 16) : value.slice(0, 5)
}

// "17:00:00" + 5 -> "17:05" (mismas reglas que el servidor: tolerancia de ingreso y cierre de salida)
export function addMinutes(time, minutes) {
  const [h, m] = formatTime(time).split(':').map(Number)
  const total = h * 60 + m + minutes
  return `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export const MARKS = {
  ingreso: 'Ingreso',
  almuerzo: 'Salida a almuerzo',
  regreso_almuerzo: 'Regreso de almuerzo',
  salida: 'Salida',
}

export function fullName(u) {
  return u ? `${u.nombres} ${u.apellidos}` : ''
}

// Opciones del formato oficial F DATH08 R06 (mismo orden que los recuadros del PDF)
export const PERMISSION_TYPES = [
  ['citas_medicas', 'Atención de citas médicas'],
  ['reposos_medicos', 'Reposos médicos'],
  ['calamidad_domestica', 'Calamidad doméstica'],
  ['asuntos_oficiales', 'Asuntos oficiales'],
  ['vacaciones_planificadas', 'Vacaciones planificadas'],
  ['anticipo_vacaciones', 'Anticipo a vacaciones'],
  ['permiso_personal', 'Permiso personal'],
]
export const PERMISSION_TYPE_LABELS = Object.fromEntries(PERMISSION_TYPES)

export default api

// Estado de un día sin timbrar (lo aprueba el jefe o un admin): texto y clase de la etiqueta
export const MISSED_DAY = {
  por_aprobar: ['Por aprobar', 'tag-alerta'],
  aprobado: ['Aprobado', 'tag-activo'],
  rechazado: ['Rechazado', 'tag-inactivo'],
}

// Descarga un archivo protegido (el enlace directo no lleva el token de acceso)
export async function downloadFile(url, name) {
  const res = await api.get(url, { responseType: 'blob' })
  const href = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = href
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(href), 10000)
}

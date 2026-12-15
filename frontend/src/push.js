// Web Push: avisos en el celular o PC aunque la app esté cerrada
import api from './api'

export const pushSupported = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

// En iPhone/iPad el push solo existe si la app se abrió desde la pantalla de inicio
export const isIosNotInstalled = () =>
  /iPhone|iPad|iPod/.test(navigator.userAgent) && !window.matchMedia('(display-mode: standalone)').matches

function keyToBytes(clave) {
  const b64 = (clave + '='.repeat((4 - (clave.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
}

async function save(sub) {
  const { endpoint, keys } = sub.toJSON()
  await api.post('/push/suscripcion', { endpoint, p256dh: keys.p256dh, auth: keys.auth })
}

// Estado al abrir la app: 'activo', 'inactivo', 'bloqueado' o null (no disponible aquí)
export async function pushStatus() {
  if (!pushSupported()) return null
  const { data } = await api.get('/push/clave')
  if (!data.clave) return null
  const reg = await navigator.serviceWorker.register('/sw.js')
  if (Notification.permission === 'denied') return 'bloqueado'
  const sub = await reg.pushManager.getSubscription()
  if (!sub || Notification.permission !== 'granted') return 'inactivo'
  await save(sub) // por si en este navegador entró otro usuario
  return 'activo'
}

export async function enablePush() {
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') return permission === 'denied' ? 'bloqueado' : 'inactivo'
  const { data } = await api.get('/push/clave')
  const reg = await navigator.serviceWorker.ready
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyToBytes(data.clave) })
  await save(sub)
  return 'activo'
}

// Al cerrar sesión este navegador deja de recibir los avisos (importante en equipos compartidos)
export async function disablePush() {
  if (!pushSupported()) return
  const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()
  if (!sub) return
  await api.post('/push/baja', { endpoint: sub.endpoint }).catch(() => {})
  await sub.unsubscribe()
}

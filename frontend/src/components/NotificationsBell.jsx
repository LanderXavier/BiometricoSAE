import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { formatDate, formatTime, getAccessToken, refreshAccessToken } from '../api'
import { enablePush, isIosNotInstalled, pushStatus } from '../push'
import useClickOutside from './useClickOutside.js'

const wait = (ms) => new Promise((r) => setTimeout(r, ms))

// Tono corto de dos notas generado por el navegador (Web Audio): sin archivos ni derechos de autor
let audio = null
function playChime() {
  try {
    audio ??= new AudioContext()
    const t = audio.currentTime
    ;[[880, 0], [1320, 0.12]].forEach(([freq, startDelay]) => {
      const osc = audio.createOscillator()
      const volume = audio.createGain()
      osc.frequency.value = freq
      volume.gain.setValueAtTime(0.0001, t + startDelay)
      volume.gain.exponentialRampToValueAtTime(0.2, t + startDelay + 0.02)
      volume.gain.exponentialRampToValueAtTime(0.0001, t + startDelay + 0.35)
      osc.connect(volume).connect(audio.destination)
      osc.start(t + startDelay)
      osc.stop(t + startDelay + 0.4)
    })
  } catch { /* navegador sin Web Audio: la alerta se ve igual */ }
}
// Los navegadores solo dejan sonar después de que la persona tocó la página una vez
if (typeof window !== 'undefined') {
  window.addEventListener('pointerdown', () => { audio ??= new AudioContext(); audio.resume() }, { once: true })
}

// Canal en vivo (SSE): el servidor manda cada notificación apenas se crea, sin recargar la página.
// Se usa fetch y no EventSource porque EventSource no deja enviar el token en la cabecera.
function useLiveNotifications(onSync, onNew) {
  const cb = useRef({ onSync, onNew })
  useEffect(() => { cb.current = { onSync, onNew } })

  useEffect(() => {
    const ctrl = new AbortController()
    async function connect() {
      let delay = 1000
      while (!ctrl.signal.aborted) {
        try {
          // Al (re)conectar se trae la lista completa por si algo llegó mientras no había conexión
          const list = await api.get('/notificaciones')
          cb.current.onSync(list.data)
          const token = getAccessToken() || await refreshAccessToken()
          const res = await fetch(`${api.defaults.baseURL}/notificaciones/stream`, {
            headers: { Authorization: `Bearer ${token}` }, signal: ctrl.signal,
          })
          if (res.status === 401) {
            await refreshAccessToken()
            continue
          }
          if (!res.ok) throw new Error(String(res.status))
          delay = 1000
          const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
          let buffer = ''
          for (;;) {
            const { value, done } = await reader.read()
            if (done) break
            buffer += value
            let end
            while ((end = buffer.indexOf('\n\n')) >= 0) {
              const block = buffer.slice(0, end)
              buffer = buffer.slice(end + 2)
              const data = block.split('\n').filter((l) => l.startsWith('data: ')).map((l) => l.slice(6)).join('')
              if (data) cb.current.onNew(JSON.parse(data))
            }
          }
        } catch {
          if (ctrl.signal.aborted) return
        }
        // Se cortó (sin internet, servidor reiniciando): se reintenta cada vez más espaciado, hasta 30 s
        await wait(delay)
        delay = Math.min(delay * 2, 30000)
      }
    }
    connect()
    // Al volver a la app (otra pestaña, celular desbloqueado) se resincroniza: lo que otro admin
    // ya atendió deja de verse como nuevo sin esperar a una reconexión
    const onReturn = () => document.visibilityState === 'visible' &&
      api.get('/notificaciones').then((r) => cb.current.onSync(r.data)).catch(() => {})
    document.addEventListener('visibilitychange', onReturn)
    return () => {
      ctrl.abort()
      document.removeEventListener('visibilitychange', onReturn)
    }
  }, [])
}

function DeviceAlerts() {
  const [status, setStatus] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => { pushStatus().then(setStatus).catch(() => setStatus(null)) }, [])

  async function enable() {
    setBusy(true)
    try {
      setStatus(await enablePush())
    } catch {
      setStatus('error')
    } finally {
      setBusy(false)
    }
  }

  if (status === null && isIosNotInstalled()) {
    return <p className="notis-push">Para recibir avisos con el iPhone bloqueado: toca <strong>Compartir → Agregar a inicio</strong> y abre la app desde ese ícono.</p>
  }
  if (status === null || status === 'activo') return null
  if (status === 'bloqueado') {
    return <p className="notis-push">Bloqueaste los avisos de este sitio. Actívalos en los permisos del navegador (el candado junto a la dirección).</p>
  }
  return (
    <div className="notis-push">
      <p>{status === 'error' ? 'No se pudieron activar. Intenta de nuevo.' : 'Recibe los avisos aunque tengas la app cerrada.'}</p>
      <button type="button" className="btn btn-small btn-primary" onClick={enable} disabled={busy}>
        {busy ? 'Activando…' : 'Activar en este dispositivo'}
      </button>
    </div>
  )
}

// Los avisos de actividades pendientes llevan a Timbrar, donde se completan; el resto, a Permisos
const linkFor = (n) => (n.biometrico_id ? '/timbrar' : '/permisos')

export default function NotificationsBell() {
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  // Alerta dentro de la página cuando llega algo nuevo
  const [notice, setNotice] = useState(null)
  const seen = useRef(null)
  const ref = useRef(null)
  const unread = items.filter((n) => !n.leida).length

  useLiveNotifications(
    (list) => {
      // Las que ya estaban se muestran solo en el contador de la campana; la alerta y el sonido
      // son para las que llegan en vivo (antes la alerta volvía a salir en cada recarga)
      seen.current = new Set(list.map((n) => n.id))
      setItems(list)
    },
    (n) => {
      if (seen.current?.has(n.id)) return
      seen.current?.add(n.id)
      setItems((prev) => [n, ...prev].slice(0, 30))
      setNotice(n)
      playChime()
    },
  )

  // La alerta se va sola a los 10 segundos
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(null), 10000)
    return () => clearTimeout(timer)
  }, [notice])

  useClickOutside(ref, open, () => setOpen(false))

  // Al cerrar el panel dejan de verse como nuevas
  useEffect(() => {
    if (!open) return
    return () => setItems((prev) => prev.map((n) => ({ ...n, leida: true })))
  }, [open])

  function toggle() {
    setOpen(!open)
    setNotice(null)
    // Al abrir se marcan como leídas en el servidor; el resaltado se mantiene hasta cerrar
    if (!open && unread) api.post('/notificaciones/leidas').catch(() => {})
  }

  // Cerrar la alerta o ir a verla cuenta como leído: si no, vuelve a salir al recargar
  function dismissNotice() {
    setNotice(null)
    setItems((prev) => prev.map((n) => ({ ...n, leida: true })))
    if (unread) api.post('/notificaciones/leidas').catch(() => {})
  }

  function remove(id) {
    setItems((prev) => prev.filter((n) => n.id !== id))
    api.delete(`/notificaciones/${id}`).catch(() => {})
  }

  function removeAll() {
    setItems([])
    api.delete('/notificaciones').catch(() => {})
  }

  return (
    <div className="notis" ref={ref}>
      <button type="button" className="notis-btn" onClick={toggle} aria-expanded={open} aria-controls="notis-panel"
        aria-label={unread ? `Notificaciones, ${unread} sin leer` : 'Notificaciones'}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
        {unread > 0 && <span className="notis-count num" aria-hidden="true">{unread > 9 ? '9+' : unread}</span>}
      </button>
      {notice && !open && (
        <div className="notis-alerta" role="alert">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
          <p>{notice.mensaje}</p>
          <Link to={linkFor(notice)} className="btn btn-small" onClick={dismissNotice}>Ver</Link>
          <button type="button" className="notis-alerta-cerrar" onClick={dismissNotice} aria-label="Cerrar alerta">
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" /></svg>
          </button>
        </div>
      )}
      {open && (
        <div id="notis-panel" className="notis-panel">
          <div className="notis-cabecera">
            <p className="notis-titulo">Notificaciones</p>
            {items.length > 0 && <button type="button" className="notis-limpiar" onClick={removeAll}>Borrar todas</button>}
          </div>
          {items.length === 0 ? (
            <p className="notis-vacio">No tienes notificaciones.</p>
          ) : (
            <ul>
              {items.map((n) => (
                <li key={n.id} className={n.leida ? undefined : 'notis-nueva'}>
                  <Link to={linkFor(n)} onClick={() => setOpen(false)}>
                    {n.mensaje}
                    <span className="notis-fecha">{formatDate(n.created_at)} {formatTime(n.created_at)}</span>
                  </Link>
                  <button type="button" className="notis-borrar" onClick={() => remove(n.id)} aria-label="Borrar esta notificación">
                    <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" /></svg>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <DeviceAlerts />
        </div>
      )}
    </div>
  )
}

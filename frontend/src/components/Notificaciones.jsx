import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { formatDate, formatHora, getAccessToken, refreshAccessToken } from '../api'
import { activarPush, esIosSinInstalar, estadoPush } from '../push'
import useCerrarFuera from './useCerrarFuera.js'

const esperar = (ms) => new Promise((r) => setTimeout(r, ms))

// Canal en vivo (SSE): el servidor manda cada notificación apenas se crea, sin recargar la página.
// Se usa fetch y no EventSource porque EventSource no deja enviar el token en la cabecera.
function useNotificacionesEnVivo(onSync, onNueva) {
  const cb = useRef({ onSync, onNueva })
  useEffect(() => { cb.current = { onSync, onNueva } })

  useEffect(() => {
    const ctrl = new AbortController()
    async function conectar() {
      let espera = 1000
      while (!ctrl.signal.aborted) {
        try {
          // Al (re)conectar se trae la lista completa por si algo llegó mientras no había conexión
          const lista = await api.get('/notificaciones')
          cb.current.onSync(lista.data)
          const token = getAccessToken() || await refreshAccessToken()
          const res = await fetch(`${api.defaults.baseURL}/notificaciones/stream`, {
            headers: { Authorization: `Bearer ${token}` }, signal: ctrl.signal,
          })
          if (res.status === 401) {
            await refreshAccessToken()
            continue
          }
          if (!res.ok) throw new Error(String(res.status))
          espera = 1000
          const lector = res.body.pipeThrough(new TextDecoderStream()).getReader()
          let buffer = ''
          for (;;) {
            const { value, done } = await lector.read()
            if (done) break
            buffer += value
            let fin
            while ((fin = buffer.indexOf('\n\n')) >= 0) {
              const bloque = buffer.slice(0, fin)
              buffer = buffer.slice(fin + 2)
              const data = bloque.split('\n').filter((l) => l.startsWith('data: ')).map((l) => l.slice(6)).join('')
              if (data) cb.current.onNueva(JSON.parse(data))
            }
          }
        } catch {
          if (ctrl.signal.aborted) return
        }
        // Se cortó (sin internet, servidor reiniciando): se reintenta cada vez más espaciado, hasta 30 s
        await esperar(espera)
        espera = Math.min(espera * 2, 30000)
      }
    }
    conectar()
    return () => ctrl.abort()
  }, [])
}

function AvisosDispositivo() {
  const [estado, setEstado] = useState(null)
  const [cargando, setCargando] = useState(false)

  useEffect(() => { estadoPush().then(setEstado).catch(() => setEstado(null)) }, [])

  async function activar() {
    setCargando(true)
    try {
      setEstado(await activarPush())
    } catch {
      setEstado('error')
    } finally {
      setCargando(false)
    }
  }

  if (estado === null && esIosSinInstalar()) {
    return <p className="notis-push">Para recibir avisos con el iPhone bloqueado: toca <strong>Compartir → Agregar a inicio</strong> y abre la app desde ese ícono.</p>
  }
  if (estado === null || estado === 'activo') return null
  if (estado === 'bloqueado') {
    return <p className="notis-push">Bloqueaste los avisos de este sitio. Actívalos en los permisos del navegador (el candado junto a la dirección).</p>
  }
  return (
    <div className="notis-push">
      <p>{estado === 'error' ? 'No se pudieron activar. Intenta de nuevo.' : 'Recibe los avisos aunque tengas la app cerrada.'}</p>
      <button type="button" className="btn btn-small btn-primary" onClick={activar} disabled={cargando}>
        {cargando ? 'Activando…' : 'Activar en este dispositivo'}
      </button>
    </div>
  )
}

export default function Notificaciones() {
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  // Alerta dentro de la página cuando llega algo nuevo
  const [alerta, setAlerta] = useState(null)
  const vistas = useRef(null)
  const ref = useRef(null)
  const sinLeer = items.filter((n) => !n.leida).length

  useNotificacionesEnVivo(
    (lista) => {
      const nuevas = lista.filter((n) => !n.leida && !vistas.current?.has(n.id))
      // Al entrar se avisa de las que ya estaban sin leer; después, solo de las que van llegando
      if (nuevas.length) setAlerta(nuevas.length === 1 ? nuevas[0].mensaje : `Tienes ${nuevas.length} notificaciones nuevas.`)
      vistas.current = new Set(lista.map((n) => n.id))
      setItems(lista)
    },
    (n) => {
      if (vistas.current?.has(n.id)) return
      vistas.current?.add(n.id)
      setItems((prev) => [n, ...prev].slice(0, 30))
      setAlerta(n.mensaje)
    },
  )

  // La alerta se va sola a los 10 segundos
  useEffect(() => {
    if (!alerta) return
    const timer = setTimeout(() => setAlerta(null), 10000)
    return () => clearTimeout(timer)
  }, [alerta])

  useCerrarFuera(ref, open, () => setOpen(false))

  // Al cerrar el panel dejan de verse como nuevas
  useEffect(() => {
    if (!open) return
    return () => setItems((prev) => prev.map((n) => ({ ...n, leida: true })))
  }, [open])

  function toggle() {
    setOpen(!open)
    setAlerta(null)
    // Al abrir se marcan como leídas en el servidor; el resaltado se mantiene hasta cerrar
    if (!open && sinLeer) api.post('/notificaciones/leidas').catch(() => {})
  }

  function borrar(id) {
    setItems((prev) => prev.filter((n) => n.id !== id))
    api.delete(`/notificaciones/${id}`).catch(() => {})
  }

  function borrarTodas() {
    setItems([])
    api.delete('/notificaciones').catch(() => {})
  }

  return (
    <div className="notis" ref={ref}>
      <button type="button" className="notis-btn" onClick={toggle} aria-expanded={open} aria-controls="notis-panel"
        aria-label={sinLeer ? `Notificaciones, ${sinLeer} sin leer` : 'Notificaciones'}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
        {sinLeer > 0 && <span className="notis-count num" aria-hidden="true">{sinLeer > 9 ? '9+' : sinLeer}</span>}
      </button>
      {alerta && !open && (
        <div className="notis-alerta" role="alert">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
          <p>{alerta}</p>
          <Link to="/permisos" className="btn btn-small" onClick={() => setAlerta(null)}>Ver</Link>
          <button type="button" className="notis-alerta-cerrar" onClick={() => setAlerta(null)} aria-label="Cerrar alerta">
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" /></svg>
          </button>
        </div>
      )}
      {open && (
        <div id="notis-panel" className="notis-panel">
          <div className="notis-cabecera">
            <p className="notis-titulo">Notificaciones</p>
            {items.length > 0 && <button type="button" className="notis-limpiar" onClick={borrarTodas}>Borrar todas</button>}
          </div>
          {items.length === 0 ? (
            <p className="notis-vacio">No tienes notificaciones.</p>
          ) : (
            <ul>
              {items.map((n) => (
                <li key={n.id} className={n.leida ? undefined : 'notis-nueva'}>
                  <Link to="/permisos" onClick={() => setOpen(false)}>
                    {n.mensaje}
                    <span className="notis-fecha">{formatDate(n.created_at)} {formatHora(n.created_at)}</span>
                  </Link>
                  <button type="button" className="notis-borrar" onClick={() => borrar(n.id)} aria-label="Borrar esta notificación">
                    <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" /></svg>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <AvisosDispositivo />
        </div>
      )}
    </div>
  )
}

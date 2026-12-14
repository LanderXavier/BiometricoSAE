import { useEffect, useState } from 'react'
import api, { formatHora, getErrorMessage, MARCAS, nombreCompleto, sumarMinutos } from '../api'
import { useAuth } from '../auth.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const ORDEN = ['ingreso', 'almuerzo', 'regreso_almuerzo', 'salida']

// Mismas reglas que el servidor
const limiteIngreso = (h) => sumarMinutos(h.hora_ingreso, h.minutos_tolerancia)
const limiteSalida = (h) => sumarMinutos(h.salida, h.minutos_cierre)

// Hora configurada que corresponde a cada marca, para compararla con la registrada
const HORA_HORARIO = {
  ingreso: (h) => `hasta las ${limiteIngreso(h)}`,
  almuerzo: (h) => `desde las ${formatHora(h.almuerzo)}`,
  regreso_almuerzo: (h) => `máx. ${h.minutos_almuerzo} min, hasta las ${formatHora(h.regreso_almuerzo)}`,
  salida: (h) => `de ${formatHora(h.salida)} a ${limiteSalida(h)}`,
}

// El reloj muestra la hora del servidor: se calcula la diferencia una vez y se suma al reloj del equipo
function useServerClock(serverNow) {
  const [now, setNow] = useState(null)
  useEffect(() => {
    if (!serverNow) return
    const offset = Date.parse(serverNow) - Date.now()
    const tick = () => setNow(new Date(Date.now() + offset))
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [serverNow])
  return now
}

export default function Timbrar() {
  const { user } = useAuth()
  const [hoy, setHoy] = useState(null)
  const [lugar, setLugar] = useState('oficina')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState(null)
  const [sending, setSending] = useState(false)
  // Confirmación grande que reemplaza al botón unos segundos tras timbrar
  const [hecho, setHecho] = useState(null)
  const now = useServerClock(hoy?.ahora)

  useEffect(() => {
    if (!hecho) return
    const timer = setTimeout(() => setHecho(null), 5000)
    return () => clearTimeout(timer)
  }, [hecho])

  function load() {
    setLoading(true)
    setError('')
    return api.get('/biometrico/hoy')
      .then((res) => setHoy(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  async function handleTimbrar() {
    const marca = hoy.siguiente
    setSending(true)
    setAviso(null)
    try {
      const res = await api.post('/biometrico/timbrar', { lugar })
      const hora = formatHora(res.data[marca])
      const extra = marca === 'ingreso' && res.data.atraso ? ' Quedó registrado como atraso.'
        : marca === 'regreso_almuerzo' && res.data.exceso_almuerzo ? ' Superaste el tiempo de almuerzo permitido.' : ''
      setHecho({ texto: `${MARCAS[marca]} registrado`, hora, extra: extra.trim() })
      await load()
    } catch (err) {
      setAviso({ tipo: 'error', texto: getErrorMessage(err) })
    } finally {
      setSending(false)
    }
  }

  if (loading && !hoy) return <Loading text="Cargando tu jornada…" />
  if (error) return <ErrorMessage text={error} onRetry={load} />

  const { horario, registro, siguiente } = hoy
  const reloj = now?.toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
  const fecha = now?.toLocaleDateString('es-EC', { weekday: 'long', day: 'numeric', month: 'long' })
  const atrasado = horario && siguiente === 'ingreso' && reloj > `${limiteIngreso(horario)}:00`
  // Pasado el límite de salida ya no se puede abrir la jornada (el servidor también lo rechaza)
  const jornadaTerminada = horario && siguiente === 'ingreso' && reloj > `${limiteSalida(horario)}:00`

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Hola, {user.nombres}</h1>
          <p className="page-meta">{nombreCompleto(user)}{user.area && ` · ${user.area.iniciales}`}{user.rol && ` · ${user.rol.role_name}`}</p>
        </div>
      </div>

      <section className="panel clock-panel" aria-labelledby="reloj-titulo">
        <h2 id="reloj-titulo" className="sr-only">Registrar marca</h2>
        <p className="clock-date">{fecha}</p>
        <p className="clock num" aria-live="off">{reloj}</p>

        {!horario && (
          <div className="alert alert-error" role="alert">
            No hay un horario activo. Pide al administrador que configure uno en Horarios.
          </div>
        )}

        {hecho && (
          <div className="timbrado-ok" role="status">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            <p className="timbrado-texto">{hecho.texto}</p>
            <p className="timbrado-hora num">{hecho.hora}</p>
            {hecho.extra && <p className="timbrado-extra">{hecho.extra}</p>}
          </div>
        )}

        {!hecho && jornadaTerminada && (
          <p className="jornada-fin">
            La jornada de hoy ya terminó (se podía marcar hasta las {limiteSalida(horario)}).
            Mañana podrás marcar tu ingreso.
          </p>
        )}

        {!hecho && !jornadaTerminada && horario && siguiente && (
          <>
            {siguiente === 'ingreso' ? (
              <fieldset className="lugar">
                <legend>¿Dónde trabajas hoy?</legend>
                {['oficina', 'domicilio'].map((op) => (
                  <label key={op} className="lugar-opcion">
                    <input type="radio" name="lugar" value={op} checked={lugar === op} onChange={() => setLugar(op)} />
                    {op === 'oficina' ? 'Oficina' : 'Domicilio'}
                  </label>
                ))}
              </fieldset>
            ) : (
              <p className="muted">Lugar de trabajo hoy: <strong>{registro.lugar === 'oficina' ? 'Oficina' : 'Domicilio'}</strong></p>
            )}
            {atrasado && (
              <p className="aviso-atraso">Ya pasó la hora de ingreso ({limiteIngreso(horario)}). Si marcas ahora quedará como atraso.</p>
            )}
            <button type="button" className="btn btn-primary btn-timbrar" onClick={handleTimbrar} disabled={sending}>
              {sending ? 'Registrando…' : `Registrar ${MARCAS[siguiente].toLowerCase()}`}
            </button>
            <p className="hint">
              {siguiente === 'salida' ? `Si no marcas la salida hasta las ${limiteSalida(horario)}, el sistema la registra solo. ` : ''}La hora la registra el sistema.
            </p>
          </>
        )}

        {!hecho && horario && !siguiente && <p className="jornada-ok">Jornada completa. Hasta mañana.</p>}

        {aviso && <div className={`alert alert-${aviso.tipo} aviso`} role={aviso.tipo === 'error' ? 'alert' : 'status'}>{aviso.texto}</div>}
      </section>

      {horario && (
        <section aria-labelledby="jornada-titulo">
          <h2 id="jornada-titulo">Tu jornada de hoy</h2>
          <ol className="jornada">
            {ORDEN.map((marca) => {
              const hora = registro?.[marca]
              const flag = (marca === 'ingreso' && registro?.atraso) ? 'Atraso'
                : (marca === 'regreso_almuerzo' && registro?.exceso_almuerzo) ? 'Exceso' : null
              const estado = hora ? 'hecha' : marca === siguiente && !jornadaTerminada ? 'actual' : 'pendiente'
              return (
                <li key={marca} className={`paso paso-${estado}`} aria-current={estado === 'actual' ? 'step' : undefined}>
                  <span className="paso-nombre">{MARCAS[marca]}</span>
                  <span className="paso-hora num">{hora ? formatHora(hora) : estado === 'actual' ? 'Siguiente' : 'Sin marcar'}</span>
                  {flag && <span className="tag tag-alerta">{flag}</span>}
                  <span className="paso-regla small">{HORA_HORARIO[marca](horario)}</span>
                </li>
              )
            })}
          </ol>
        </section>
      )}
    </>
  )
}

import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { formatDate, formatTime, getErrorMessage, MARKS, fullName, addMinutes } from '../api'
import { useAuth } from '../auth.jsx'
import { useDrawerLink } from '../components/Drawer.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const ORDER = ['ingreso', 'almuerzo', 'regreso_almuerzo', 'salida']

// Mismas reglas que el servidor. La tolerancia y el cierre son internos: al empleado solo se le muestran las horas oficiales
const limiteIngreso = (h) => addMinutes(h.hora_ingreso, h.minutos_tolerancia)
const limiteSalida = (h) => addMinutes(h.salida, h.minutos_cierre)

// Hora configurada que corresponde a cada marca, para compararla con la registrada
const SCHEDULE_TIME = {
  ingreso: (h) => `hasta las ${formatTime(h.hora_ingreso)}`,
  almuerzo: (h) => `desde las ${formatTime(h.almuerzo)}`,
  regreso_almuerzo: (h) => `máx. ${h.minutos_almuerzo} min, hasta las ${formatTime(h.regreso_almuerzo)}`,
  salida: (h) => `desde las ${formatTime(h.salida)}`,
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

export default function Punch() {
  const { user } = useAuth()
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [today, setToday] = useState(null)
  const [place, setPlace] = useState('oficina')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState(null)
  const [sending, setSending] = useState(false)
  // Confirmación grande que reemplaza al botón unos segundos tras timbrar
  const [finished, setFinished] = useState(location.state?.timbrado ?? null)
  const now = useServerClock(today?.ahora)

  useEffect(() => {
    if (!finished) return
    const timer = setTimeout(() => setFinished(null), 5000)
    return () => clearTimeout(timer)
  }, [finished])

  function load() {
    setLoading(true)
    setError('')
    return api.get('/biometrico/hoy')
      .then((res) => setToday(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  async function punch(actividades = []) {
    const mark = today.siguiente
    const res = await api.post('/biometrico/timbrar', { lugar: place, actividades })
    const time = formatTime(res.data[mark])
    const extra = mark === 'ingreso' && res.data.atraso ? ' Quedó registrado como atraso.' : ''
    setFinished({ text: `${MARKS[mark]} registrado`, time, extra: extra.trim() })
    await load()
  }

  async function handlePunch() {
    setSending(true)
    setMessage(null)
    try {
      await punch()
    } catch (err) {
      setMessage({ tipo: 'error', text: getErrorMessage(err) })
    } finally {
      setSending(false)
    }
  }

  if (loading && !today) return <Loading text="Cargando tu jornada…" />
  if (error) return <ErrorMessage text={error} onRetry={load} />

  const { horario: schedule, registro: record, siguiente, pendientes = [] } = today
  // La salida pide las actividades del día (salvo permiso de día completo)
  const asksActivities = siguiente === 'salida' && today.horas_actividades > 0
  const clock = now?.toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
  const date = now?.toLocaleDateString('es-EC', { weekday: 'long', day: 'numeric', month: 'long' })
  const late = schedule && siguiente === 'ingreso' && clock > `${limiteIngreso(schedule)}:00`
  // Pasado el límite de salida ya no se puede abrir la jornada (el servidor también lo rechaza)
  const dayFinished = schedule && siguiente === 'ingreso' && clock > `${limiteSalida(schedule)}:00`

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Hola, {user.nombres}</h1>
          <p className="page-meta">{fullName(user)}{user.area && ` · ${user.area.iniciales}`}{user.rol && ` · ${user.rol.role_name}`}</p>
        </div>
      </div>

      {location.state?.message && <div className="alert alert-success" role="status">{location.state.message}</div>}

      {pendientes.map(({ registro: r, horas_actividades: max }) => (
        <section key={r.id} className="panel pendiente-panel" aria-labelledby={`pendiente-${r.id}`}>
          <h2 id={`pendiente-${r.id}`}>Actividades pendientes del <span className="fecha-pendiente">{formatDate(r.fecha)}</span></h2>
          <p className="muted">
            {r.salida_automatica ? 'Tu salida se marcó sola porque no la registraste.' : 'Esa jornada se cerró sin actividades.'}
            {' '}Registra lo que hiciste para que ese día quede confirmado.
          </p>
          {max > 0 ? (
            <Link to={`/timbrar/pendiente/${r.id}/actividades`} state={drawerLink} className="btn btn-primary">
              Registrar actividades<span className="sr-only"> del {formatDate(r.fecha)}</span>
            </Link>
          ) : (
            <p className="muted">Ese día tuviste permiso de jornada completa: no hay actividades que registrar.</p>
          )}
        </section>
      ))}

      <section className="panel clock-panel" aria-labelledby="reloj-titulo">
        <h2 id="reloj-titulo" className="sr-only">Registrar marca</h2>
        <p className="clock-date">{date}</p>
        <p className="clock num" aria-live="off">{clock}</p>

        {!schedule && (
          <div className="alert alert-error" role="alert">
            No hay un horario activo. Pide al administrador que configure uno en Horarios.
          </div>
        )}

        {finished && (
          <div className="timbrado-ok" role="status">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            <p className="timbrado-texto">{finished.text}</p>
            <p className="timbrado-hora num">{finished.time}</p>
            {finished.extra && <p className="timbrado-extra">{finished.extra}</p>}
          </div>
        )}

        {!finished && dayFinished && (
          <p className="jornada-fin">
            La jornada de hoy ya terminó.
            Mañana podrás marcar tu ingreso.
          </p>
        )}

        {!finished && !dayFinished && schedule && siguiente && (
          <>
            {siguiente === 'ingreso' ? (
              <fieldset className="lugar">
                <legend>¿Dónde trabajas hoy?</legend>
                {['oficina', 'domicilio'].map((op) => (
                  <label key={op} className="lugar-opcion">
                    <input type="radio" name="lugar" value={op} checked={place === op} onChange={() => setPlace(op)} />
                    {op === 'oficina' ? 'Oficina' : 'Domicilio'}
                  </label>
                ))}
              </fieldset>
            ) : (
              <p className="muted">Lugar de trabajo hoy: <strong>{record.lugar === 'oficina' ? 'Oficina' : 'Domicilio'}</strong></p>
            )}
            {late && (
              <p className="aviso-atraso">Ya pasó la hora de ingreso ({formatTime(schedule.hora_ingreso)}). Si marcas ahora quedará como atraso.</p>
            )}
            {asksActivities ? (
              <Link to="/timbrar/salida" state={drawerLink} className="btn btn-primary btn-timbrar">
                Registrar salida
              </Link>
            ) : (
              <button type="button" className="btn btn-primary btn-timbrar" onClick={handlePunch} disabled={sending}>
                {sending ? 'Registrando…' : `Registrar ${MARKS[siguiente].toLowerCase()}`}
              </button>
            )}
            <p className="hint">
              La hora la registra el sistema.
            </p>
          </>
        )}

        {!finished && schedule && !siguiente && <p className="jornada-ok">Jornada completa. Hasta mañana.</p>}

        {message && <div className={`alert alert-${message.tipo} aviso`} role={message.tipo === 'error' ? 'alert' : 'status'}>{message.text}</div>}
      </section>

      {schedule && (
        <section aria-labelledby="jornada-titulo">
          <h2 id="jornada-titulo">Tu jornada de hoy</h2>
          <ol className="jornada">
            {ORDER.map((mark) => {
              const time = record?.[mark]
              const flag = (mark === 'ingreso' && record?.atraso) ? 'Atraso'
                : (mark === 'regreso_almuerzo' && record?.regreso_automatico) || (mark === 'salida' && record?.salida_automatica) ? 'Automático' : null
              const status = time ? 'hecha' : mark === siguiente && !dayFinished ? 'actual' : 'pendiente'
              return (
                <li key={mark} className={`paso paso-${status}`} aria-current={status === 'actual' ? 'step' : undefined}>
                  <span className="paso-nombre">{MARKS[mark]}</span>
                  <span className="paso-hora num">{time ? formatTime(time) : status === 'actual' ? 'Siguiente' : 'Sin marcar'}</span>
                  {flag && <span className="tag tag-alerta">{flag}</span>}
                  <span className="paso-regla small">{SCHEDULE_TIME[mark](schedule)}</span>
                </li>
              )
            })}
          </ol>
        </section>
      )}
    </>
  )
}

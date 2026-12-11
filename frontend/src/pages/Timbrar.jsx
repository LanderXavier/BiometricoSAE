import { useEffect, useState } from 'react'
import api, { formatDate, formatHora, getErrorMessage, MARCAS, nombreCompleto } from '../api'
import { useAuth } from '../auth.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const ORDEN = ['ingreso', 'almuerzo', 'regreso_almuerzo', 'salida']

// Misma regla que el servidor: la salida se puede marcar hasta una hora después de la del horario
function limiteSalida(h) {
  const [hh, mm] = formatHora(h.salida).split(':').map(Number)
  return `${String(hh + 1).padStart(2, '0')}:${String(mm).padStart(2, '0')}`
}

// Hora configurada que corresponde a cada marca, para compararla con la registrada
const HORA_HORARIO = {
  ingreso: (h) => `hasta las ${formatHora(h.hora_ingreso)}`,
  almuerzo: (h) => `desde las ${formatHora(h.almuerzo)}`,
  regreso_almuerzo: (h) => `máx. ${h.minutos_almuerzo} min, hasta las ${formatHora(h.regreso_almuerzo)}`,
  salida: (h) => `de ${formatHora(h.salida)} a ${limiteSalida(h)}`,
}

// Si el sistema cerró la salida porque el empleado no la marcó, se le pregunta si hizo horas extra
function OlvidoSalida({ olvido, esHoy, onDone }) {
  const [extra, setExtra] = useState(false)
  const [nota, setNota] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const dia = esHoy ? 'Hoy' : `El ${formatDate(olvido.fecha)}`

  async function responder(horasExtra) {
    setSending(true)
    setError('')
    try {
      await api.post(`/biometrico/${olvido.id}/aviso`, { horas_extra: horasExtra, nota })
      await onDone()
    } catch (err) {
      setError(getErrorMessage(err))
      setSending(false)
    }
  }

  if (olvido.aviso_estado === 'pendiente') {
    return (
      <div className="olvido olvido-enviado" role="status">
        <p><strong>Tu aviso de horas extra está con el administrador.</strong></p>
        <p className="small">{dia === 'Hoy' ? 'De hoy' : `Del ${formatDate(olvido.fecha)}`}. Él pondrá tu hora real de salida; no tienes que hacer nada más.</p>
      </div>
    )
  }

  return (
    <section className="olvido" aria-labelledby="olvido-titulo">
      <h2 id="olvido-titulo">¿Se te pasó marcar la salida?</h2>
      <p>
        {dia} no alcanzaste a marcarla, así que la registramos a las <strong>{formatHora(olvido.salida)}</strong>,
        la hora de tu horario. ¿Te quedaste trabajando más tiempo?
      </p>
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {!extra ? (
        <div className="olvido-acciones">
          <button type="button" className="btn btn-primary" onClick={() => setExtra(true)} disabled={sending}>Sí, hice horas extra</button>
          <button type="button" className="btn" onClick={() => responder(false)} disabled={sending}>No, salí a mi hora</button>
        </div>
      ) : (
        <>
          <div className="field">
            <label htmlFor="nota">¿Hasta qué hora te quedaste y en qué? <span className="optional">(opcional)</span></label>
            <textarea id="nota" rows={2} maxLength={300} value={nota} onChange={(e) => setNota(e.target.value)}
              placeholder="Ej.: hasta las 19:30, cerrando el informe mensual" />
          </div>
          <div className="olvido-acciones">
            <button type="button" className="btn btn-primary" onClick={() => responder(true)} disabled={sending}>
              {sending ? 'Enviando…' : 'Avisar al administrador'}
            </button>
            <button type="button" className="btn" onClick={() => setExtra(false)} disabled={sending}>Volver</button>
          </div>
        </>
      )}
    </section>
  )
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

  const { horario, registro, siguiente, olvido } = hoy
  const reloj = now?.toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
  const fecha = now?.toLocaleDateString('es-EC', { weekday: 'long', day: 'numeric', month: 'long' })
  // Misma regla que el servidor: atraso si la hora supera la de ingreso
  const atrasado = horario && siguiente === 'ingreso' && reloj > `${formatHora(horario.hora_ingreso)}:00`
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

      {olvido && <OlvidoSalida olvido={olvido} esHoy={olvido.id === registro?.id} onDone={load} />}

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
            Mañana podrás marcar tu ingreso. Si estás trabajando fuera de horario, avísale al administrador.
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
              <p className="aviso-atraso">Ya pasó la hora de ingreso ({formatHora(horario.hora_ingreso)}). Si marcas ahora quedará como atraso.</p>
            )}
            <button type="button" className="btn btn-primary btn-timbrar" onClick={handleTimbrar} disabled={sending}>
              {sending ? 'Registrando…' : `Registrar ${MARCAS[siguiente].toLowerCase()}`}
            </button>
            <p className="hint">
              {siguiente === 'salida' ? `Puedes marcar la salida hasta las ${limiteSalida(horario)}. ` : ''}La hora la registra el sistema.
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

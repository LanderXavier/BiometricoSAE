import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { formatDate, formatHora, getErrorMessage, nombreCompleto } from '../api'
import SalidaEditor from '../components/SalidaEditor.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

function estado(r) {
  if (r.salida) return r.salida_automatica ? `Salida automática ${formatHora(r.salida)}` : `Salió ${formatHora(r.salida)}`
  if (r.almuerzo && !r.regreso_almuerzo) return 'En almuerzo'
  return 'Trabajando'
}

export default function Inicio() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  function load() {
    return api.get('/biometrico/dashboard')
      .then((res) => { setData(res.data); setError('') })
      .catch((err) => setError(getErrorMessage(err)))
  }

  // Se actualiza solo cada minuto para ver quién va llegando
  useEffect(() => {
    load()
    const timer = setInterval(load, 60 * 1000)
    return () => clearInterval(timer)
  }, [])

  if (error && !data) return <ErrorMessage text={error} onRetry={load} />
  if (!data) return <Loading text="Cargando el resumen del día…" />

  const { registros, sin_ingreso, avisos, empleados_activos, horario } = data
  const trabajando = registros.filter((r) => !r.salida).length
  const atrasos = registros.filter((r) => r.atraso).length
  const fecha = new Date(data.ahora).toLocaleDateString('es-EC', { weekday: 'long', day: 'numeric', month: 'long' })

  const stats = [
    { label: 'Ingresaron hoy', value: registros.length, of: empleados_activos },
    { label: 'Trabajando ahora', value: trabajando },
    { label: 'Atrasos', value: atrasos, alert: atrasos > 0 },
    { label: 'Avisos de horas extra', value: avisos.length, alert: avisos.length > 0 },
  ]

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Resumen del día</h1>
          <p className="page-meta"><span className="capitalize">{fecha}</span>
            {horario && <span>Horario {formatHora(horario.hora_ingreso)} – {formatHora(horario.salida)}</span>}
          </p>
        </div>
      </div>

      {!horario && (
        <div className="alert alert-error" role="alert">
          <span>No hay un horario activo: nadie puede timbrar.</span>
          <Link to="/horarios" className="btn btn-small">Configurar horario</Link>
        </div>
      )}

      <ul className="stats" aria-label="Indicadores de hoy">
        {stats.map((s) => (
          <li key={s.label} className={`stat${s.alert ? ' stat-alerta' : ''}`}>
            <span className="stat-value num">{s.value}{s.of !== undefined && <span className="stat-of"> / {s.of}</span>}</span>
            <span className="stat-label">{s.label}</span>
          </li>
        ))}
      </ul>

      <section aria-labelledby="avisos-titulo">
        <h2 id="avisos-titulo">Avisos de horas extra</h2>
        {avisos.length === 0 ? (
          <p className="muted">No hay avisos pendientes.</p>
        ) : (
          <ul className="avisos">
            {avisos.map((r) => (
              <li key={r.id} className="panel aviso-item">
                <div>
                  <p className="row-title">{nombreCompleto(r.user)}</p>
                  <p className="small muted">
                    {formatDate(r.fecha)} · ingresó {formatHora(r.ingreso)} · el sistema cerró a las {formatHora(r.salida)}
                  </p>
                  {r.aviso_nota && <p className="aviso-nota">“{r.aviso_nota}”</p>}
                </div>
                <SalidaEditor registro={r} onSaved={load} label="Poner hora real" />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="hoy-titulo">
        <h2 id="hoy-titulo">Jornada de hoy</h2>
        {registros.length === 0 ? (
          <Empty><p>Todavía nadie ha marcado su ingreso hoy.</p></Empty>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Empleado</th>
                <th scope="col">Ingreso</th>
                <th scope="col">Lugar</th>
                <th scope="col">Estado</th>
              </tr>
            </thead>
            <tbody>
              {registros.map((r) => (
                <tr key={r.id}>
                  <td data-label="Empleado" className="cell-head">
                    <span className="row-title">{nombreCompleto(r.user)}</span>
                    {r.user.area && <span className="row-sub">{r.user.area.iniciales}</span>}
                  </td>
                  <td data-label="Ingreso">
                    <span className="cell-hora"><span className="num">{formatHora(r.ingreso)}</span>
                      {r.atraso && <span className="tag tag-alerta">Atraso</span>}</span>
                  </td>
                  <td data-label="Lugar">{r.lugar === 'oficina' ? 'Oficina' : 'Domicilio'}</td>
                  <td data-label="Estado">{estado(r)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section aria-labelledby="faltan-titulo">
        <h2 id="faltan-titulo">Sin marcar ingreso ({sin_ingreso.length})</h2>
        {sin_ingreso.length === 0
          ? <p className="muted">Todos los empleados activos ya marcaron.</p>
          : <ul className="chips">{sin_ingreso.map((u) => <li key={u.id}>{nombreCompleto(u)}</li>)}</ul>}
      </section>
    </>
  )
}

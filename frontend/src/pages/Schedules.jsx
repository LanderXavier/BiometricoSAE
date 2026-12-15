import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { formatTime, getErrorMessage } from '../api'
import { useDrawerLink } from '../components/Drawer.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

export default function Schedules() {
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [schedules, setSchedules] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  function load() {
    setLoading(true)
    setError('')
    api.get('/horarios')
      .then((res) => setSchedules(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Horarios</h1>
          <p className="page-meta">Solo un horario está activo. Las marcaciones se validan contra él.</p>
        </div>
        <Link to="/horarios/nuevo" state={drawerLink} className="btn btn-primary">Registrar horario</Link>
      </div>

      {location.state?.message && <div className="alert alert-success" role="status">{location.state.message}</div>}

      {loading && <Loading text="Cargando horarios…" />}
      {!loading && error && <ErrorMessage text={error} onRetry={load} />}
      {!loading && !error && schedules.length === 0 && (
        <Empty><p>No hay horarios. Registra uno y márcalo como activo para que los empleados puedan timbrar.</p></Empty>
      )}
      {!loading && !error && schedules.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Ingreso hasta</th>
              <th scope="col">Almuerzo desde</th>
              <th scope="col">Regreso hasta</th>
              <th scope="col">Salida desde</th>
              <th scope="col">Tiempo de almuerzo</th>
              <th scope="col">Tolerancia / cierre</th>
              <th scope="col">Estado</th>
              <th scope="col"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {schedules.map((h) => (
              <tr key={h.id}>
                <td data-label="Ingreso hasta" className="num">{formatTime(h.hora_ingreso)}</td>
                <td data-label="Almuerzo desde" className="num">{formatTime(h.almuerzo)}</td>
                <td data-label="Regreso hasta" className="num">{formatTime(h.regreso_almuerzo)}</td>
                <td data-label="Salida desde" className="num">{formatTime(h.salida)}</td>
                <td data-label="Tiempo de almuerzo" className="num">{h.minutos_almuerzo} min</td>
                <td data-label="Tolerancia / cierre" className="num">{h.minutos_tolerancia} / {h.minutos_cierre} min</td>
                <td data-label="Estado">
                  <span className={`tag ${h.is_active ? 'tag-activo' : 'tag-inactivo'}`}>{h.is_active ? 'Activo' : 'Inactivo'}</span>
                </td>
                <td className="actions">
                  <Link to={`/horarios/${h.id}/editar`} state={drawerLink} className="btn btn-small">
                    Editar<span className="sr-only"> horario de {formatTime(h.hora_ingreso)}</span>
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

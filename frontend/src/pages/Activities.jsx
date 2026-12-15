import { useEffect, useState } from 'react'
import api, { formatDate, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const today = new Date()
const weekAgo = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 7)

// Lo que hizo cada uno por día. El admin y el Director Ejecutivo ven a todos; el responsable, a su área; el resto, lo suyo
export default function Activities() {
  const { user } = useAuth()
  const [filters, setFilters] = useState({ desde: iso(weekAgo), hasta: iso(today) })
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  function load() {
    setLoading(true)
    setError('')
    api.get('/biometrico/actividades', { params: filters })
      .then((res) => setRecords(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [filters])

  const set = (e) => setFilters({ ...filters, [e.target.name]: e.target.value })
  const seesOthers = records.some((r) => r.user.id !== user.id) || user.is_admin || user.rol?.nivel === 'ejecutivo'

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{seesOthers ? 'Actividades' : 'Mis actividades'}</h1>
          <p className="page-meta">Lo que se registró al marcar la salida. Una jornada sin actividades queda pendiente.</p>
        </div>
      </div>

      <div className="filters">
        <div className="field">
          <label htmlFor="desde">Desde</label>
          <input id="desde" name="desde" type="date" value={filters.desde} max={filters.hasta} onChange={set} />
        </div>
        <div className="field">
          <label htmlFor="hasta">Hasta</label>
          <input id="hasta" name="hasta" type="date" value={filters.hasta} min={filters.desde} onChange={set} />
        </div>
      </div>

      {loading && <Loading text="Cargando actividades…" />}
      {!loading && error && <ErrorMessage text={error} onRetry={load} />}
      {!loading && !error && records.length === 0 && (
        <Empty><p>No hay jornadas cerradas entre esas fechas.</p></Empty>
      )}
      {!loading && !error && records.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Fecha</th>
              {seesOthers && <th scope="col">Empleado</th>}
              <th scope="col">Actividades</th>
              <th scope="col">Horas</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.id}>
                <td data-label="Fecha" className="num cell-head">{formatDate(r.fecha)}</td>
                {seesOthers && (
                  <td data-label="Empleado">
                    <span className="row-title">{fullName(r.user)}</span>
                    {r.user.area && <span className="row-sub">{r.user.area.iniciales}</span>}
                  </td>
                )}
                <td data-label="Actividades">
                  {r.actividades_pendientes ? <span className="tag tag-alerta">Pendiente</span> : (
                    <ul className="actividades-lista">
                      {r.actividades.map((a) => <li key={a.id}>{a.descripcion} <span className="muted num">· {a.horas} h</span></li>)}
                    </ul>
                  )}
                </td>
                <td data-label="Horas" className="num">{r.actividades.reduce((s, a) => s + a.horas, 0) || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

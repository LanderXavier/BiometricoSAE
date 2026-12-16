import { useEffect, useState } from 'react'
import api, { MISSED_DAY, formatDate, formatTime, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import ClockOutEditor from '../components/ClockOutEditor.jsx'
import RowToggle from '../components/RowToggle.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

// Fecha local en formato YYYY-MM-DD para los <input type="date">
const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const today = new Date()
const monthStart = new Date(today.getFullYear(), today.getMonth(), 1)

function TimeCell({ value, flag }) {
  if (!value) return <span className="muted">Sin marcar</span>
  return (
    <span className="cell-hora">
      <span className="num">{formatTime(value)}</span>
      {flag && <span className="tag tag-alerta">{flag}</span>}
    </span>
  )
}

export default function Records() {
  const { user } = useAuth()
  const isAdmin = user.is_admin
  const [filters, setFilters] = useState({ desde: iso(monthStart), hasta: iso(today), user_id: '', id_area: '' })
  const [records, setRecords] = useState([])
  const [employees, setEmployees] = useState([])
  const [areas, setAreas] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  // Filas desplegadas en el celular
  const [open, setOpen] = useState({})
  const toggle = (id) => setOpen((o) => ({ ...o, [id]: !o[id] }))

  useEffect(() => {
    if (!isAdmin) return
    api.get('/users').then((res) => setEmployees(res.data)).catch(() => {})
    api.get('/areas').then((res) => setAreas(res.data)).catch(() => {})
  }, [isAdmin])

  function load() {
    setLoading(true)
    setError('')
    const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v))
    api.get('/biometrico', { params })
      .then((res) => setRecords(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [filters])

  const set = (e) => setFilters({ ...filters, [e.target.name]: e.target.value })

  return (
    <>
      <div className="page-header">
        <h1>{isAdmin ? 'Registros de asistencia' : 'Mis registros'}</h1>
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
        {isAdmin && (
          <>
            <div className="field">
              <label htmlFor="id_area">Área</label>
              <select id="id_area" name="id_area" value={filters.id_area} onChange={set}>
                <option value="">Todas</option>
                {areas.map((a) => <option key={a.id} value={a.id}>{a.iniciales} · {a.nombre}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="user_id">Empleado</label>
              <select id="user_id" name="user_id" value={filters.user_id} onChange={set}>
                <option value="">Todos</option>
                {employees.map((u) => <option key={u.id} value={u.id}>{fullName(u)}</option>)}
              </select>
            </div>
          </>
        )}
      </div>

      {loading && <Loading text="Cargando registros…" />}
      {!loading && error && <ErrorMessage text={error} onRetry={load} />}
      {!loading && !error && records.length === 0 && (
        <Empty><p>No hay marcaciones entre esas fechas. Cambia el rango o los filtros.</p></Empty>
      )}
      {!loading && !error && records.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Fecha</th>
              {isAdmin && <th scope="col">Empleado</th>}
              <th scope="col">Lugar</th>
              <th scope="col">Ingreso</th>
              <th scope="col">Almuerzo</th>
              <th scope="col">Regreso</th>
              <th scope="col">Salida</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.id} className={open[r.id] ? 'abierta' : undefined}>
                <td data-label="Fecha" className="num cell-head">
                  <RowToggle open={!!open[r.id]} onToggle={() => toggle(r.id)} fecha={formatDate(r.fecha)}>
                    {isAdmin && <span className="fila-quien">{fullName(r.user)}</span>}
                    {r.sin_timbrar ? (
                      <span className={`tag ${MISSED_DAY[r.estado][1]}`}>Sin timbrar · {MISSED_DAY[r.estado][0]}</span>
                    ) : (
                      <>
                        <span className="num">{formatTime(r.ingreso)} → {r.salida ? formatTime(r.salida) : 'sin salida'}</span>
                        {(r.atraso || r.actividades_pendientes) && (
                          <span className="tag tag-alerta">{r.actividades_pendientes ? 'Sin actividades' : 'Atraso'}</span>
                        )}
                      </>
                    )}
                  </RowToggle>
                </td>
                {isAdmin && (
                  <td data-label="Empleado">
                    <span className="row-title">{fullName(r.user)}</span>
                    {r.user.area && <span className="row-sub">{r.user.area.iniciales}</span>}
                  </td>
                )}
                <td data-label="Lugar">{r.lugar === 'oficina' ? 'Oficina' : 'Domicilio'}</td>
                <td data-label="Ingreso"><TimeCell value={r.ingreso} flag={r.atraso && 'Atraso'} /></td>
                <td data-label="Almuerzo"><TimeCell value={r.almuerzo} /></td>
                <td data-label="Regreso"><TimeCell value={r.regreso_almuerzo} flag={r.regreso_automatico && 'Automático'} /></td>
                <td data-label="Salida">
                  <span className="cell-salida">
                    <TimeCell value={r.salida} flag={r.actividades_pendientes ? 'Sin actividades' : r.salida_automatica && 'Automática'} />
                    {isAdmin && r.salida && r.user.id !== user.id && <ClockOutEditor registro={r} onSaved={load} />}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

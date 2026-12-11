import { useEffect, useState } from 'react'
import api, { formatDate, formatHora, getErrorMessage, nombreCompleto } from '../api'
import { useAuth } from '../auth.jsx'
import SalidaEditor from '../components/SalidaEditor.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

// Fecha local en formato YYYY-MM-DD para los <input type="date">
const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const hoy = new Date()
const inicioMes = new Date(hoy.getFullYear(), hoy.getMonth(), 1)

function Hora({ value, flag }) {
  if (!value) return <span className="muted">Sin marcar</span>
  return (
    <span className="cell-hora">
      <span className="num">{formatHora(value)}</span>
      {flag && <span className="tag tag-alerta">{flag}</span>}
    </span>
  )
}

export default function Registros() {
  const { user } = useAuth()
  const isAdmin = user.is_admin
  const [filtros, setFiltros] = useState({ desde: iso(inicioMes), hasta: iso(hoy), user_id: '', id_area: '' })
  const [registros, setRegistros] = useState([])
  const [empleados, setEmpleados] = useState([])
  const [areas, setAreas] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!isAdmin) return
    api.get('/users').then((res) => setEmpleados(res.data)).catch(() => {})
    api.get('/areas').then((res) => setAreas(res.data)).catch(() => {})
  }, [isAdmin])

  function load() {
    setLoading(true)
    setError('')
    const params = Object.fromEntries(Object.entries(filtros).filter(([, v]) => v))
    api.get('/biometrico', { params })
      .then((res) => setRegistros(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [filtros])

  const set = (e) => setFiltros({ ...filtros, [e.target.name]: e.target.value })

  return (
    <>
      <div className="page-header">
        <h1>{isAdmin ? 'Registros de asistencia' : 'Mis registros'}</h1>
      </div>

      <div className="filters">
        <div className="field">
          <label htmlFor="desde">Desde</label>
          <input id="desde" name="desde" type="date" value={filtros.desde} max={filtros.hasta} onChange={set} />
        </div>
        <div className="field">
          <label htmlFor="hasta">Hasta</label>
          <input id="hasta" name="hasta" type="date" value={filtros.hasta} min={filtros.desde} onChange={set} />
        </div>
        {isAdmin && (
          <>
            <div className="field">
              <label htmlFor="id_area">Área</label>
              <select id="id_area" name="id_area" value={filtros.id_area} onChange={set}>
                <option value="">Todas</option>
                {areas.map((a) => <option key={a.id} value={a.id}>{a.iniciales} · {a.nombre}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="user_id">Empleado</label>
              <select id="user_id" name="user_id" value={filtros.user_id} onChange={set}>
                <option value="">Todos</option>
                {empleados.map((u) => <option key={u.id} value={u.id}>{nombreCompleto(u)}</option>)}
              </select>
            </div>
          </>
        )}
      </div>

      {loading && <Loading text="Cargando registros…" />}
      {!loading && error && <ErrorMessage text={error} onRetry={load} />}
      {!loading && !error && registros.length === 0 && (
        <Empty><p>No hay marcaciones entre esas fechas. Cambia el rango o los filtros.</p></Empty>
      )}
      {!loading && !error && registros.length > 0 && (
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
            {registros.map((r) => (
              <tr key={r.id}>
                <td data-label="Fecha" className="num cell-head">{formatDate(r.fecha)}</td>
                {isAdmin && (
                  <td data-label="Empleado">
                    <span className="row-title">{nombreCompleto(r.user)}</span>
                    {r.user.area && <span className="row-sub">{r.user.area.iniciales}</span>}
                  </td>
                )}
                <td data-label="Lugar">{r.lugar === 'oficina' ? 'Oficina' : 'Domicilio'}</td>
                <td data-label="Ingreso"><Hora value={r.ingreso} flag={r.atraso && 'Atraso'} /></td>
                <td data-label="Almuerzo"><Hora value={r.almuerzo} /></td>
                <td data-label="Regreso"><Hora value={r.regreso_almuerzo} flag={r.exceso_almuerzo && 'Exceso'} /></td>
                <td data-label="Salida">
                  <span className="cell-salida">
                    <Hora value={r.salida} flag={r.aviso_estado === 'pendiente' ? 'Horas extra' : r.salida_automatica && 'Automática'} />
                    {isAdmin && r.salida && <SalidaEditor registro={r} onSaved={load} />}
                  </span>
                  {r.aviso_nota && <span className="row-sub">“{r.aviso_nota}”</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

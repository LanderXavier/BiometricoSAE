import { useEffect, useRef, useState } from 'react'
import api, { MISSED_DAY, formatDate, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import ActivitiesForm from '../components/ActivitiesForm.jsx'
import RowToggle from '../components/RowToggle.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const today = new Date()
const weekAgo = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 7)
const thisMonth = iso(today).slice(0, 7)

// Espera el máximo de horas del día; con permiso de día completo no hay actividades que registrar
function MaxHoursGate({ max, onCancel, children }) {
  if (max === null) return <Loading text="Revisando tus permisos de ese día…" />
  if (max > 0) return children
  return (
    <>
      <p>Ese día tienes permiso aprobado por toda la jornada: no hay actividades que registrar.</p>
      <button type="button" className="btn" onClick={onCancel}>Cerrar</button>
    </>
  )
}

// Lo que hizo cada uno por día. El admin y el Director Ejecutivo ven a todos; el responsable, a su área; el resto, lo suyo
export default function Activities() {
  const { user } = useAuth()
  const [filters, setFilters] = useState({ desde: iso(weekAgo), hasta: iso(today) })
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  // Filas desplegadas en el celular
  const [open, setOpen] = useState({})
  const toggle = (id) => setOpen((o) => ({ ...o, [id]: !o[id] }))
  // Panel de arriba: corregir las actividades de un día, o registrar un día que no se pudo timbrar
  const [editing, setEditing] = useState(null)
  const [newDay, setNewDay] = useState(null)
  const [message, setMessage] = useState('')
  // Días hábiles en los que no timbró: salen en la lista con el botón Registrar
  const [missing, setMissing] = useState([])
  const panelRef = useRef(null)
  const approvesAll = user.is_admin || user.rol?.nivel === 'ejecutivo'
  const canApprove = (r) => r.user.id !== user.id && (approvesAll || r.user.area?.responsable?.id === user.id)
  const canEdit = (r) => r.user.id === user.id && r.estado !== 'rechazado' && (r.actividades_pendientes || r.fecha.slice(0, 7) === thisMonth)

  useEffect(() => { if (editing || newDay) panelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [editing, newDay])

  // Máximo de horas del día: 8 menos los permisos aprobados (lo calcula el servidor)
  const [maxHours, setMaxHours] = useState(null)
  function loadMax(fecha) {
    setMaxHours(null)
    api.get('/biometrico/horas-actividades', { params: { fecha } })
      .then((res) => setMaxHours(res.data.horas))
      .catch((err) => setError(getErrorMessage(err)))
  }
  function openEdit(r) { setNewDay(null); setMessage(''); setEditing(r); loadMax(r.fecha) }
  function openNewDay(fecha) { setEditing(null); setMessage(''); setNewDay({ fecha, lugar: 'domicilio' }); loadMax(fecha) }
  const done = (text) => { setEditing(null); setNewDay(null); setMessage(text); load() }

  async function saveEdit(actividades) {
    await api.post(`/biometrico/${editing.id}/actividades`, { actividades })
    done(`Actividades del ${formatDate(editing.fecha)} guardadas.`)
  }

  async function saveNewDay(actividades) {
    await api.post('/biometrico/sin-timbrar', { ...newDay, actividades })
    done(`Día ${formatDate(newDay.fecha)} enviado. Tu jefe o un administrador lo tiene que aprobar.`)
  }

  async function review(r, aprobado) {
    try {
      await api.put(`/biometrico/${r.id}/revisar`, { aprobado })
      setMessage(`Día ${formatDate(r.fecha)} de ${fullName(r.user)} ${aprobado ? 'aprobado' : 'rechazado'}.`)
      load()
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  function load() {
    setLoading(true)
    setError('')
    Promise.all([
      api.get('/biometrico/actividades', { params: filters }),
      user.username === 'admin' ? { data: [] } : api.get('/biometrico/sin-timbrar'),
    ])
      .then(([res, miss]) => { setRecords(res.data); setMissing(miss.data) })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [filters])

  const set = (e) => setFilters({ ...filters, [e.target.name]: e.target.value })
  // Los días sin timbrar se mezclan con las jornadas, del más reciente al más antiguo
  const inRange = missing.filter((f) => f >= filters.desde && f <= filters.hasta)
  const rows = [...records, ...inRange.map((fecha) => ({ fecha, falta: true }))].sort((a, b) => b.fecha.localeCompare(a.fecha))
  const seesOthers = records.some((r) => r.user.id !== user.id) || user.is_admin || user.rol?.nivel === 'ejecutivo'

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{seesOthers ? 'Actividades' : 'Mis actividades'}</h1>
          <p className="page-meta">Lo que se registró al marcar la salida. Una jornada sin actividades queda pendiente. Puedes corregir las de este mes.</p>
        </div>
      </div>

      {missing.length > 0 && (
        <div className="alert alert-aviso dias-faltan" role="status">
          <p>Tienes {missing.length === 1 ? '1 día' : `${missing.length} días`} sin timbrar. Regístralos y los aprueba tu jefe o un administrador:</p>
          <div className="dias-faltan-lista">
            {missing.map((f) => (
              <button key={f} type="button" className="btn btn-small" onClick={() => openNewDay(f)}>
                <span className="sr-only">Registrar el </span>{formatDate(f)}
              </button>
            ))}
          </div>
        </div>
      )}

      {message && <div className="alert alert-success" role="status">{message}</div>}

      {editing && (
        <section ref={panelRef} className="panel actividades-panel" aria-labelledby="editar-titulo">
          <h2 id="editar-titulo">Actividades del {formatDate(editing.fecha)}</h2>
          <MaxHoursGate max={maxHours} onCancel={() => setEditing(null)}>
            <ActivitiesForm key={editing.id} id={`editar-${editing.id}`} max={maxHours} initial={editing.actividades}
              submitLabel="Guardar actividades" onSubmit={saveEdit} onCancel={() => setEditing(null)} />
          </MaxHoursGate>
        </section>
      )}

      {newDay && (
        <section ref={panelRef} className="panel actividades-panel" aria-labelledby="nuevo-titulo">
          <h2 id="nuevo-titulo">Registrar el <span className="fecha-pendiente">{formatDate(newDay.fecha)}</span> sin timbrar</h2>
          <p className="muted">Lo aprueba tu jefe o un administrador.</p>
          <div className="field-row">
            <div className="field">
              <label htmlFor="nuevo-lugar">Dónde trabajaste</label>
              <select id="nuevo-lugar" value={newDay.lugar} onChange={(e) => setNewDay({ ...newDay, lugar: e.target.value })}>
                <option value="domicilio">Domicilio</option>
                <option value="oficina">Oficina</option>
              </select>
            </div>
          </div>
          <MaxHoursGate max={maxHours} onCancel={() => setNewDay(null)}>
            <ActivitiesForm key={newDay.fecha} id="nuevo" max={maxHours} submitLabel="Enviar para aprobación" onSubmit={saveNewDay} onCancel={() => setNewDay(null)} />
          </MaxHoursGate>
        </section>
      )}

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
      {!loading && !error && rows.length === 0 && (
        <Empty><p>No hay jornadas cerradas entre esas fechas.</p></Empty>
      )}
      {!loading && !error && rows.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Fecha</th>
              {seesOthers && <th scope="col">Empleado</th>}
              <th scope="col">Actividades</th>
              <th scope="col">Horas</th>
              <th scope="col"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => r.falta ? (
              <tr key={`falta-${r.fecha}`} className={`fila-falta${open[r.fecha] ? ' abierta' : ''}`}>
                <td data-label="Fecha" className="num cell-head">
                  <RowToggle open={!!open[r.fecha]} onToggle={() => toggle(r.fecha)} fecha={formatDate(r.fecha)}>
                    {seesOthers && <span className="fila-quien">{fullName(user)}</span>}
                    <span className="tag tag-peligro">Sin timbrar</span>
                  </RowToggle>
                </td>
                {seesOthers && <td data-label="Empleado"><span className="row-title">{fullName(user)}</span></td>}
                <td data-label="Actividades"><span className="muted">No hay registro de este día.</span></td>
                <td data-label="Total" className="num fila-total">—</td>
                <td className="actions">
                  <div className="acciones-fila">
                    <button type="button" className="btn btn-small btn-primary" onClick={() => openNewDay(r.fecha)}>
                      Registrar<span className="sr-only"> el {formatDate(r.fecha)}</span>
                    </button>
                  </div>
                </td>
              </tr>
            ) : (
              <tr key={r.id} className={open[r.id] ? 'abierta' : undefined}>
                <td data-label="Fecha" className="num cell-head">
                  <RowToggle open={!!open[r.id]} onToggle={() => toggle(r.id)} fecha={formatDate(r.fecha)}>
                    {seesOthers && <span className="fila-quien">{fullName(r.user)}</span>}
                    {r.sin_timbrar && <span className={`tag ${MISSED_DAY[r.estado][1]}`}>Sin timbrar · {MISSED_DAY[r.estado][0]}</span>}
                    {r.actividades_pendientes ? <span className="tag tag-alerta">Pendiente</span> : (
                      <span>{r.actividades.length} {r.actividades.length === 1 ? 'actividad' : 'actividades'} · <span className="num">{r.actividades.reduce((s, a) => s + a.horas, 0)} h</span></span>
                    )}
                  </RowToggle>
                </td>
                {seesOthers && (
                  <td data-label="Empleado">
                    <span className="row-title">{fullName(r.user)}</span>
                    {r.user.area && <span className="row-sub">{r.user.area.iniciales}</span>}
                  </td>
                )}
                <td data-label="Actividades">
                  {r.sin_timbrar && (
                    <p className="sin-timbrar-nota">
                      <span className={`tag ${MISSED_DAY[r.estado][1]}`}>Sin timbrar · {MISSED_DAY[r.estado][0]}</span>
                      {r.revisor && <span className="muted"> por {fullName(r.revisor)}</span>}
                    </p>
                  )}
                  {r.actividades_pendientes ? <span className="tag tag-alerta">Pendiente</span> : (
                    <ul className="actividades-lista">
                      {r.actividades.map((a) => <li key={a.id}>{a.descripcion} <span className="muted num">· {a.horas} h</span></li>)}
                    </ul>
                  )}
                </td>
                <td data-label="Total" className="num fila-total">{r.actividades.length ? `${r.actividades.reduce((s, a) => s + a.horas, 0)} h` : '—'}</td>
                <td className="actions">
                  <div className="acciones-fila">
                    {canEdit(r) && (
                      <button type="button" className="btn btn-small" onClick={() => openEdit(r)}>
                        {r.actividades_pendientes ? 'Registrar' : 'Editar'}<span className="sr-only"> actividades del {formatDate(r.fecha)}</span>
                      </button>
                    )}
                    {r.estado === 'por_aprobar' && canApprove(r) && (
                      <>
                        <button type="button" className="btn btn-small btn-primary" onClick={() => review(r, true)}>
                          Aprobar<span className="sr-only"> día de {fullName(r.user)}</span>
                        </button>
                        <button type="button" className="btn btn-small" onClick={() => review(r, false)}>
                          Rechazar<span className="sr-only"> día de {fullName(r.user)}</span>
                        </button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

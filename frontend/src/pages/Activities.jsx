import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import api, { MISSED_DAY, downloadFile, formatDate, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { useDrawerLink } from '../components/Drawer.jsx'
import RowToggle from '../components/RowToggle.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const today = new Date()
const weekAgo = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 7)
const thisMonth = iso(today).slice(0, 7)

// Lo que hizo cada uno por día. El admin y el Director Ejecutivo ven a todos; el responsable, a su área; el resto, lo suyo
export default function Activities() {
  const { user } = useAuth()
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [searchParams, setSearchParams] = useSearchParams()
  // Los filtros viven en la URL: al cerrar el panel lateral se conservan
  const filters = {
    desde: searchParams.get('desde') || iso(weekAgo),
    hasta: searchParams.get('hasta') || iso(today),
  }
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  // Filas desplegadas en el celular
  const [open, setOpen] = useState({})
  const toggle = (id) => setOpen((o) => ({ ...o, [id]: !o[id] }))
  const [message, setMessage] = useState(location.state?.message || '')
  // Días hábiles en los que no timbró: salen en la lista con el botón Registrar
  const [missing, setMissing] = useState([])
  // Reporte mensual en Excel: mes, empleado visible y estado del botón
  const [reportMonth, setReportMonth] = useState(thisMonth)
  const [reportUsers, setReportUsers] = useState([])
  const [reportUserId, setReportUserId] = useState(user.id)
  const [reporting, setReporting] = useState(false)
  const approvesAll = user.is_admin || user.rol?.nivel === 'ejecutivo'
  const canApprove = (r) => r.user.id !== user.id && (approvesAll || r.user.area?.responsable?.id === user.id)
  const canEdit = (r) => r.user.id === user.id && r.estado !== 'rechazado' && (r.actividades_pendientes || r.fecha.slice(0, 7) === thisMonth)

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
      api.get('/biometrico/actividades', { params: { desde: filters.desde, hasta: filters.hasta } }),
      user.username === 'admin' ? { data: [] } : api.get('/biometrico/sin-timbrar'),
      api.get('/biometrico/usuarios-actividades'),
    ])
      .then(([res, miss, usersRes]) => {
        setRecords(res.data)
        setMissing(miss.data)
        setReportUsers(usersRes.data)
        setReportUserId((prev) => (usersRes.data.some((u) => u.id === prev) ? prev : (usersRes.data[0]?.id ?? user.id)))
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  async function downloadReport() {
    if (!reportMonth) return
    const target = reportUsers.find((u) => u.id === reportUserId)
    const who = (target ? fullName(target) : 'empleado').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
    setReporting(true)
    setError('')
    try {
      await downloadFile(`/biometrico/reporte-mensual?mes=${encodeURIComponent(reportMonth)}&user_id=${reportUserId}`,
        `reporte-actividades-${who}-${reportMonth}.xlsx`)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setReporting(false)
    }
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [filters.desde, filters.hasta])

  const set = (e) => {
    const next = { ...filters, [e.target.name]: e.target.value }
    setSearchParams({ desde: next.desde, hasta: next.hasta }, { replace: true })
  }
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

      <div className="reporte-mensual">
        <div className="field">
          <label htmlFor="reporte-mes">Reporte mensual</label>
          <input id="reporte-mes" type="month" value={reportMonth} onChange={(e) => setReportMonth(e.target.value)} />
        </div>
        {reportUsers.length > 1 && (
          <div className="field">
            <label htmlFor="reporte-empleado">Empleado</label>
            <select id="reporte-empleado" value={reportUserId} onChange={(e) => setReportUserId(Number(e.target.value))}>
              {reportUsers.map((u) => (
                <option key={u.id} value={u.id}>{fullName(u)}{u.area ? ` · ${u.area.iniciales}` : ''}</option>
              ))}
            </select>
          </div>
        )}
        <button type="button" className="btn btn-primary" onClick={downloadReport} disabled={reporting || !reportMonth}>
          {reporting ? 'Generando…' : 'Descargar reporte (Excel)'}
        </button>
      </div>

      {missing.length > 0 && (
        <div className="alert alert-aviso dias-faltan" role="status">
          <p>Tienes {missing.length === 1 ? '1 día' : `${missing.length} días`} sin timbrar. Regístralos y los aprueba tu jefe o un administrador:</p>
          <div className="dias-faltan-lista">
            {missing.map((f) => (
              <Link key={f} to={`/actividades/sin-timbrar/${f}`} state={drawerLink} className="btn btn-small">
                <span className="sr-only">Registrar el </span>{formatDate(f)}
              </Link>
            ))}
          </div>
        </div>
      )}

      {message && <div className="alert alert-success" role="status">{message}</div>}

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
                    <Link to={`/actividades/sin-timbrar/${r.fecha}`} state={drawerLink} className="btn btn-small btn-primary">
                      Registrar<span className="sr-only"> el {formatDate(r.fecha)}</span>
                    </Link>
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
                      {r.actividades.map((a) => (
                        <li key={a.id}>
                          {a.descripcion} <span className="muted num">· {a.horas} h</span>
                          {(a.productos_entregados != null || a.anexos) && (
                            <span className="actividad-entrega muted">
                              {a.productos_entregados != null && (
                                <span>{a.productos_entregados} {a.productos_entregados === 1 ? 'producto entregado' : 'productos entregados'}</span>
                              )}
                              {a.anexos && <span>Anexos: {a.anexos}</span>}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td data-label="Total" className="num fila-total">{r.actividades.length ? `${r.actividades.reduce((s, a) => s + a.horas, 0)} h` : '—'}</td>
                <td className="actions">
                  <div className="acciones-fila">
                    {canEdit(r) && (
                      <Link to={`/actividades/${r.id}/editar`} state={drawerLink} className="btn btn-small">
                        {r.actividades_pendientes ? 'Registrar' : 'Editar'}<span className="sr-only"> actividades del {formatDate(r.fecha)}</span>
                      </Link>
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

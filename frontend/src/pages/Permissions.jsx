import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { downloadFile, formatDate, formatTime, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { useDrawerLink } from '../components/Drawer.jsx'
import FilePicker from '../components/FilePicker.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const STATUSES = { pendiente: ['Pendiente', 'tag-alerta'], aprobado: ['Aprobado', 'tag-activo'], rechazado: ['Rechazado', 'tag-inactivo'] }
const FILTERS = [['pendiente', 'Pendientes'], ['aprobado', 'Aprobados'], ['rechazado', 'Rechazados'], ['', 'Todos']]

function when(p) {
  return p.hora_desde ? `${formatTime(p.hora_desde)} – ${formatTime(p.hora_hasta)}` : 'Día completo'
}

export default function Permissions() {
  const { user } = useAuth()
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [permissions, setPermissions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  // El admin entra directo a lo que tiene que revisar
  const [statusFilter, setStatusFilter] = useState(user.is_admin || user.rol?.nivel === 'ejecutivo' ? 'pendiente' : '')
  // ¿Puede aprobar este permiso? Admin o responsable del área del que pide; nunca el propio
  const approvesAll = user.is_admin || user.rol?.nivel === 'ejecutivo'
  const canApprove = (p) => p.user.id !== user.id && (approvesAll || p.user.area?.responsable?.id === user.id)
  const [reviewing, setReviewing] = useState(null)
  // Permiso que se está aprobando: se abre un recuadro para adjuntar el PDF firmado
  const [approving, setApproving] = useState(null)
  const [signedFile, setSignedFile] = useState(null)
  const [approveError, setApproveError] = useState('')

  function openApprove(p) {
    setApproving(approving === p.id ? null : p.id)
    setSignedFile(null)
    setApproveError('')
  }

  async function confirmApprove(e, p) {
    e.preventDefault()
    if (!signedFile) return setApproveError('Adjunta el PDF del permiso firmado por ti.')
    if (!/\.pdf$/i.test(signedFile.name) && signedFile.type !== 'application/pdf') return setApproveError('El archivo debe ser un PDF.')
    if (signedFile.size > 10 * 1024 * 1024) return setApproveError('El PDF pesa más de 10 MB.')
    setApproveError('')
    if (await review(p, true, signedFile, setApproveError)) setApproving(null)
  }

  function load() {
    return api.get('/permisos')
      .then((res) => { setPermissions(res.data); setError('') })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  // Aprobar va con el PDF firmado por quien aprueba; rechazar, sin archivo
  async function review(p, aprobado, file, onError = setError) {
    const data = new FormData()
    data.append('aprobado', aprobado)
    if (file) data.append('archivo', file)
    setReviewing(p.id)
    try {
      await api.put(`/permisos/${p.id}/revisar`, data)
      await load()
      return true
    } catch (err) {
      onError(getErrorMessage(err))
      return false
    } finally {
      setReviewing(null)
    }
  }

  const count = (status) => permissions.filter((p) => !status || p.estado === status).length
  const visible = permissions.filter((p) => !statusFilter || p.estado === statusFilter)
  // El admin y el responsable de un área ven permisos de otras personas: se muestra de quién es cada uno
  const seesOthers = approvesAll || permissions.some((p) => p.user.id !== user.id)

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{seesOthers ? 'Permisos' : 'Mis permisos'}</h1>
          <p className="page-meta">Para un día o unas horas que todavía no llegan. Lo aprueba un administrador.</p>
        </div>
        <Link to="/permisos/nuevo" state={drawerLink} className="btn btn-primary btn-icon">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
          Pedir permiso
        </Link>
      </div>

      {location.state?.message && <div className="alert alert-success" role="status">{location.state.message}</div>}
      {error && <ErrorMessage text={error} onRetry={load} />}

      {loading && <Loading text="Cargando permisos…" />}
      {!loading && permissions.length === 0 && (
        <Empty><p>Todavía no hay permisos. Usa <strong>Pedir permiso</strong> cuando necesites faltar o salir unas horas.</p></Empty>
      )}

      {!loading && permissions.length > 0 && (
        <>
          <div className="filtro-estado" role="group" aria-label="Filtrar por estado">
            {FILTERS.map(([value, label]) => (
              <button key={value} type="button" aria-pressed={statusFilter === value} onClick={() => setStatusFilter(value)}>
                {label} <span className="num">{count(value)}</span>
              </button>
            ))}
          </div>

          {visible.length === 0 ? (
            <p className="muted">No hay permisos en este estado.</p>
          ) : (
            <ul className="permisos">
              {visible.map((p) => {
                const [status, tag] = STATUSES[p.estado]
                const isMine = p.user.id === user.id
                const canReview = p.estado === 'pendiente' && canApprove(p)
                const action = isMine && p.estado === 'pendiente' ? 'Editar' : isMine || user.is_admin ? 'Ver' : null
                return (
                  <li key={p.id} className={`permiso permiso-${p.estado}`}>
                    <div className="permiso-fecha num">
                      <span className="permiso-dia">{formatDate(p.fecha).slice(0, 5)}</span>
                      <span className="permiso-anio">{p.fecha.slice(0, 4)}</span>
                    </div>
                    <div className="permiso-info">
                      {seesOthers && (
                        <p className="row-title">{fullName(p.user)}{p.user.area && <span className="row-sub-inline"> · {p.user.area.iniciales}</span>}</p>
                      )}
                      <p className="permiso-cuando">{when(p)}</p>
                      <p className="permiso-motivo">{p.motivo}</p>
                      <div className="permiso-pdfs">
                        {p.documento_nombre && (
                          <button type="button" className="link-btn" onClick={() => downloadFile(`/permisos/${p.id}/documento`, p.documento_nombre).catch((err) => setError(getErrorMessage(err)))}>
                            PDF solicitud
                          </button>
                        )}
                        {p.firmado_nombre && (
                          <button type="button" className="link-btn" onClick={() => downloadFile(`/permisos/${p.id}/firmado`, p.firmado_nombre).catch((err) => setError(getErrorMessage(err)))}>
                            PDF firmado
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="permiso-estado">
                      <span className={`tag ${tag}`}>{status}</span>
                      {p.revisor && <span className="row-sub">por {fullName(p.revisor)}</span>}
                      {seesOthers && p.estado === 'pendiente' && p.user.id === user.id && (
                        <span className="row-sub">Lo aprueba un administrador o el responsable de tu área</span>
                      )}
                      <div className="permiso-acciones">
                        {action && (
                          <Link to={`/permisos/${p.id}/editar`} state={drawerLink} className="btn btn-small">
                            {action}<span className="sr-only"> permiso del {formatDate(p.fecha)}</span>
                          </Link>
                        )}
                        {canReview && (
                          <>
                          <button type="button" className="btn btn-small btn-primary" disabled={reviewing === p.id}
                            aria-expanded={approving === p.id} aria-controls={`aprobar-${p.id}`} onClick={() => openApprove(p)}>
                            Aprobar<span className="sr-only"> permiso de {fullName(p.user)}</span>
                          </button>
                          <button type="button" className="btn btn-small" disabled={reviewing === p.id} onClick={() => review(p, false)}>
                            Rechazar<span className="sr-only"> permiso de {fullName(p.user)}</span>
                          </button>
                          </>
                        )}
                      </div>
                    </div>
                    {approving === p.id && (
                      <form id={`aprobar-${p.id}`} className="permiso-aprobar" onSubmit={(e) => confirmApprove(e, p)} noValidate>
                        <FilePicker id={`firmado-${p.id}`} label="PDF del permiso firmado por ti" required autoFocus file={signedFile}
                          hint="Descarga el PDF de la solicitud, fírmalo y súbelo aquí. Hasta 10 MB."
                          onChange={(f) => { setSignedFile(f); setApproveError('') }} />
                        {approveError && <ErrorMessage text={approveError} />}
                        <div className="permiso-acciones">
                          <button type="submit" className="btn btn-small btn-primary" disabled={reviewing === p.id}>
                            {reviewing === p.id ? 'Aprobando…' : 'Confirmar aprobación'}
                          </button>
                          <button type="button" className="btn btn-small" onClick={() => setApproving(null)}>Cancelar</button>
                        </div>
                      </form>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
        </>
      )}
    </>
  )
}

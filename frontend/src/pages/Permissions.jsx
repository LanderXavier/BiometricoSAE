import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { PERMISSION_TYPE_LABELS, downloadFile, formatDate, formatTime, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { useDrawerLink, useDrawer } from '../components/Drawer.jsx'
import Drawer from '../components/Drawer.jsx'
import FilePicker from '../components/FilePicker.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const STATUSES = { pendiente: ['Pendiente', 'tag-alerta'], aprobado: ['Aprobado', 'tag-activo'], rechazado: ['Rechazado', 'tag-inactivo'] }
const FILTERS = [['pendiente', 'Pendientes'], ['aprobado', 'Aprobados'], ['rechazado', 'Rechazados'], ['', 'Todos']]

function statusOf(p) {
  if (p.estado === 'pendiente' && !p.con_firma_solicitante) return ['Por firmar', 'tag-alerta']
  return STATUSES[p.estado]
}

function when(p) {
  const start = formatDate(p.fecha)
  const end = p.fecha_fin && p.fecha_fin !== p.fecha ? ` al ${formatDate(p.fecha_fin)}` : ''
  const hours = p.hora_desde ? `${formatTime(p.hora_desde)} – ${formatTime(p.hora_hasta)}` : 'Día completo'
  return `${start}${end} · ${hours}`
}

function timeline(p) {
  const finalized = p.estado === 'aprobado' || p.estado === 'rechazado'
  const steps = [
    { key: 'generado', label: 'PDF generado', done: !!p.documento_nombre || finalized },
    { key: 'firmado_solicitante', label: 'Firmado por solicitante', done: p.con_firma_solicitante || finalized },
    { key: 'enviado', label: 'Enviado a aprobación', done: p.con_firma_solicitante || finalized },
    { key: 'aprobado', label: 'Aprobado', done: p.estado === 'aprobado' },
  ]
  if (p.estado === 'rechazado') {
    steps.push({ key: 'rechazado', label: 'Rechazado', done: true })
  }
  return steps
}

function PermisoDetalle({ p, user, drawerLink, downloadFile, setError, getErrorMessage, canApprove, approverFile, setApproverFile, approveError, setApproveError, reviewing, review, confirmApprove }) {
  const drawer = useDrawer()
  const isMine = p.user.id === user.id
  const isDraft = p.estado === 'pendiente' && !p.con_firma_solicitante
  const signedByRequester = p.con_firma_solicitante && (p.documento_firmado_nombre || p.documento_nombre)
  const canReview = p.estado === 'pendiente' && p.con_firma_solicitante && canApprove(p)

  return (
    <div className="permiso-detalle-drawer">
      <div className="permiso-detalle-header">
        <h3>{isMine ? 'Mi permiso' : 'Permiso de ' + fullName(p.user)}</h3>
        <span className={`tag ${statusOf(p)[1]}`}>{statusOf(p)[0]}</span>
      </div>

      <div className="permiso-timeline">
        {timeline(p).map((step, i) => (
          <div key={step.key} className={`timeline-paso ${step.done ? 'hecho' : ''} ${i === 1 && p.con_firma_solicitante && p.estado === 'pendiente' ? 'actual' : ''}`}>
            <div className="timeline-marcador" aria-hidden="true">
              {step.done ? (
                <svg viewBox="0 0 20 20"><path d="M4.5 10.5l3.5 3.5 7.5-8" /></svg>
              ) : (
                <span>{i + 1}</span>
              )}
            </div>
            <div className="timeline-texto">
              <strong>{step.label}</strong>
              {step.key === 'generado' && p.documento_nombre && <p className="num">{p.documento_nombre}</p>}
              {step.key === 'firmado_solicitante' && p.documento_firmado_nombre && <p className="num">{p.documento_firmado_nombre}</p>}
              {step.key === 'aprobado' && p.firmado_nombre && <p className="num">{p.firmado_nombre}</p>}
            </div>
          </div>
        ))}
      </div>

      <div className="permiso-detalle-acciones">
        {isMine && isDraft && p.documento_nombre && (
          <>
            <button type="button" className="btn btn-primary" onClick={() => downloadFile(`/permisos/${p.id}/documento`, p.documento_nombre).catch((err) => setError(getErrorMessage(err)))}>
              Descargar PDF para firmar
            </button>
            <Link to={`/permisos/${p.id}/editar`} state={drawerLink} className="btn btn-small">
              Volver a editar
            </Link>
          </>
        )}

        {isMine && !isDraft && p.estado === 'pendiente' && (
          <p className="hint">PDF firmado enviado. Esperando aprobación.</p>
        )}

        {signedByRequester && !canReview && (
          <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${p.id}/documento-firmado`, signedByRequester).catch((err) => setError(getErrorMessage(err)))}>
            Ver PDF firmado por solicitante
          </button>
        )}

        {!p.con_firma_solicitante && p.documento_nombre && !isMine && (
          <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${p.id}/documento`, p.documento_nombre).catch((err) => setError(getErrorMessage(err)))}>
            Ver PDF de la solicitud
          </button>
        )}

        {p.firmado_nombre && (
          <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${p.id}/firmado`, p.firmado_nombre).catch((err) => setError(getErrorMessage(err)))}>
            Ver PDF final firmado
          </button>
        )}

        {canReview && (
          <div className="permiso-aprobar-panel">
            <p className="hint">Descarga el PDF firmado por quien solicita, fírmalo con tu programa aparte y sube el mismo PDF ya firmado.</p>
            {signedByRequester && (
              <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${p.id}/documento-firmado`, signedByRequester).catch((err) => setApproveError(getErrorMessage(err)))}>
                Descargar PDF firmado por solicitante
              </button>
            )}
            <FilePicker id={`archivo-aprobar-${p.id}`} label="PDF firmado por quien autoriza"
              hint="Adjunta el mismo PDF ya firmado. Se guardará como documento final con las dos firmas."
              file={approverFile} onChange={(file) => { setApproverFile(file); setApproveError('') }} />
            {approveError && <ErrorMessage text={approveError} />}
            <div className="permiso-acciones">
              <button type="button" className="btn btn-primary" disabled={reviewing === p.id || !approverFile} onClick={() => confirmApprove(p)}>
                {reviewing === p.id ? 'Subiendo y aprobando…' : 'Subir PDF y aprobar'}
              </button>
              <button type="button" className="btn" disabled={reviewing === p.id} onClick={() => { review(p, false); drawer.close(); }}>
                Rechazar
              </button>
            </div>
          </div>
        )}

        {(isMine || user.is_admin) && p.estado !== 'pendiente' && (
          <p className="hint">Este permiso ya fue {p.estado}. No se puede modificar.</p>
        )}
      </div>
    </div>
  )
}

export default function Permissions() {
  const { user } = useAuth()
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [permissions, setPermissions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [statusFilter, setStatusFilter] = useState(user.is_admin || user.rol?.nivel === 'ejecutivo' ? 'pendiente' : '')
  const approvesAll = user.is_admin || user.rol?.nivel === 'ejecutivo'
  const canApprove = (p) => p.user.id !== user.id && (approvesAll || p.user.area?.responsable?.id === user.id)
  const [reviewing, setReviewing] = useState(null)
  const [selected, setSelected] = useState(null)
  const [approverFile, setApproverFile] = useState(null)
  const [approveError, setApproveError] = useState('')

  function openDetail(p) {
    setSelected(p.id === selected ? null : p.id)
  }

  async function confirmApprove(p) {
    if (!approverFile) return setApproveError('Elige el PDF firmado para aprobar el permiso.')
    setApproveError('')
    if (await review(p, true, approverFile, setApproveError)) {
      setSelected(null)
      setApproverFile(null)
    }
  }

  function load() {
    return api.get('/permisos')
      .then((res) => { setPermissions(res.data); setError('') })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  async function review(p, aprobado, file = null, onError = setError) {
    const data = new FormData()
    data.append('aprobado', aprobado)
    if (file) data.append('archivo', file, file.name)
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
  const seesOthers = approvesAll || permissions.some((p) => p.user.id !== user.id)

  const p = selected ? permissions.find((x) => x.id === selected) : null

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{seesOthers ? 'Permisos' : 'Mis permisos'}</h1>
          <p className="page-meta">Llena el formato oficial, descarga y firma el PDF aparte; luego lo autoriza tu jefe o un administrador.</p>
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
              {visible.map((perm) => {
                const [status, tag] = statusOf(perm)
                return (
                  <li key={perm.id} className={`permiso permiso-${perm.estado}`} onClick={() => openDetail(perm)}>
                    <div className="permiso-fecha num">
                      <span className="permiso-dia">{formatDate(perm.fecha).slice(0, 5)}</span>
                      <span className="permiso-anio">{perm.fecha.slice(0, 4)}</span>
                    </div>
                    <div className="permiso-info">
                      {seesOthers && (
                        <p className="row-title">{fullName(perm.user)}{perm.user.area && <span className="row-sub-inline"> · {perm.user.area.iniciales}</span>}</p>
                      )}
                      {perm.tipo_permiso && <p className="permiso-tipo">{PERMISSION_TYPE_LABELS[perm.tipo_permiso] || perm.tipo_permiso}</p>}
                      <p className="permiso-cuando num">{when(perm)}</p>
                      <p className="permiso-motivo">{perm.motivo}</p>
                    </div>
                    <div className="permiso-estado">
                      <span className={`tag ${tag}`}>{status}</span>
                      {perm.revisor && <span className="row-sub">por {fullName(perm.revisor)}</span>}
                      {seesOthers && perm.estado === 'pendiente' && perm.user.id === user.id && (
                        <span className="row-sub">Lo aprueba un administrador o el responsable de tu área</span>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </>
      )}

      {p && (
        <Drawer onClose={() => setSelected(null)}>
          <PermisoDetalle
            p={p}
            user={user}
            drawerLink={drawerLink}
            onClose={() => setSelected(null)}
            downloadFile={downloadFile}
            setError={setError}
            getErrorMessage={getErrorMessage}
            canApprove={canApprove}
            approverFile={approverFile}
            setApproverFile={setApproverFile}
            approveError={approveError}
            setApproveError={setApproveError}
            reviewing={reviewing}
            review={review}
            confirmApprove={confirmApprove}
          />
        </Drawer>
      )}
    </>
  )
}
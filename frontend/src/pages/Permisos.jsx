import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { formatDate, formatHora, getErrorMessage, nombreCompleto } from '../api'
import { useAuth } from '../auth.jsx'
import { useDrawerLink } from '../components/Drawer.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const ESTADOS = { pendiente: ['Pendiente', 'tag-alerta'], aprobado: ['Aprobado', 'tag-activo'], rechazado: ['Rechazado', 'tag-inactivo'] }
const FILTROS = [['pendiente', 'Pendientes'], ['aprobado', 'Aprobados'], ['rechazado', 'Rechazados'], ['', 'Todos']]

function cuando(p) {
  return p.hora_desde ? `${formatHora(p.hora_desde)} – ${formatHora(p.hora_hasta)}` : 'Día completo'
}

export default function Permisos() {
  const { user } = useAuth()
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [permisos, setPermisos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  // El admin entra directo a lo que tiene que revisar
  const [filtro, setFiltro] = useState(user.is_admin ? 'pendiente' : '')
  const [revisando, setRevisando] = useState(null)

  function load() {
    return api.get('/permisos')
      .then((res) => { setPermisos(res.data); setError('') })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  async function revisar(p, aprobado) {
    setRevisando(p.id)
    try {
      await api.put(`/permisos/${p.id}/revisar`, { aprobado })
      await load()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setRevisando(null)
    }
  }

  const contar = (estado) => permisos.filter((p) => !estado || p.estado === estado).length
  const visibles = permisos.filter((p) => !filtro || p.estado === filtro)

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{user.is_admin ? 'Permisos' : 'Mis permisos'}</h1>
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
      {!loading && permisos.length === 0 && (
        <Empty><p>Todavía no hay permisos. Usa <strong>Pedir permiso</strong> cuando necesites faltar o salir unas horas.</p></Empty>
      )}

      {!loading && permisos.length > 0 && (
        <>
          <div className="filtro-estado" role="group" aria-label="Filtrar por estado">
            {FILTROS.map(([value, label]) => (
              <button key={value} type="button" aria-pressed={filtro === value} onClick={() => setFiltro(value)}>
                {label} <span className="num">{contar(value)}</span>
              </button>
            ))}
          </div>

          {visibles.length === 0 ? (
            <p className="muted">No hay permisos en este estado.</p>
          ) : (
            <ul className="permisos">
              {visibles.map((p) => {
                const [estado, tag] = ESTADOS[p.estado]
                const esMio = p.user.id === user.id
                const puedeRevisar = user.is_admin && p.estado === 'pendiente' && !esMio
                const accion = esMio && p.estado === 'pendiente' ? 'Editar' : esMio || user.is_admin ? 'Ver' : null
                return (
                  <li key={p.id} className={`permiso permiso-${p.estado}`}>
                    <div className="permiso-fecha num">
                      <span className="permiso-dia">{formatDate(p.fecha).slice(0, 5)}</span>
                      <span className="permiso-anio">{p.fecha.slice(0, 4)}</span>
                    </div>
                    <div className="permiso-info">
                      {user.is_admin && (
                        <p className="row-title">{nombreCompleto(p.user)}{p.user.area && <span className="row-sub-inline"> · {p.user.area.iniciales}</span>}</p>
                      )}
                      <p className="permiso-cuando">{cuando(p)}</p>
                      <p className="permiso-motivo">{p.motivo}</p>
                    </div>
                    <div className="permiso-estado">
                      <span className={`tag ${tag}`}>{estado}</span>
                      {p.revisor && <span className="row-sub">por {nombreCompleto(p.revisor)}</span>}
                      {user.is_admin && p.estado === 'pendiente' && p.user.id === user.id && (
                        <span className="row-sub">Lo aprueba otro administrador</span>
                      )}
                      <div className="permiso-acciones">
                        {accion && (
                          <Link to={`/permisos/${p.id}/editar`} state={drawerLink} className="btn btn-small">
                            {accion}<span className="sr-only"> permiso del {formatDate(p.fecha)}</span>
                          </Link>
                        )}
                        {puedeRevisar && (
                          <>
                          <button type="button" className="btn btn-small btn-primary" disabled={revisando === p.id} onClick={() => revisar(p, true)}>
                            Aprobar<span className="sr-only"> permiso de {nombreCompleto(p.user)}</span>
                          </button>
                          <button type="button" className="btn btn-small" disabled={revisando === p.id} onClick={() => revisar(p, false)}>
                            Rechazar<span className="sr-only"> permiso de {nombreCompleto(p.user)}</span>
                          </button>
                          </>
                        )}
                      </div>
                    </div>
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

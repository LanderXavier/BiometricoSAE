import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import api, { getErrorMessage, nombreCompleto } from '../api'
import { useDrawerLink } from '../components/Drawer.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

export default function Users() {
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [users, setUsers] = useState([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  function loadUsers() {
    setLoading(true)
    setError('')
    api.get('/users', { params: search.trim() ? { q: search.trim() } : {} })
      .then((res) => setUsers(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    const timer = setTimeout(loadUsers, 300)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search])

  return (
    <>
      <div className="page-header">
        <h1>Empleados</h1>
        <Link to="/empleados/nuevo" state={drawerLink} className="btn btn-primary">Registrar empleado</Link>
      </div>

      {location.state?.message && <div className="alert alert-success" role="status">{location.state.message}</div>}

      <div className="filters">
        <div className="field">
          <label htmlFor="search">Buscar por nombre, usuario o correo</label>
          <input id="search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
      </div>

      {loading && <Loading text="Cargando empleados…" />}
      {!loading && error && <ErrorMessage text={error} onRetry={loadUsers} />}
      {!loading && !error && users.length === 0 && <Empty><p>Ningún empleado coincide con la búsqueda.</p></Empty>}
      {!loading && !error && users.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Empleado</th>
              <th scope="col">Área</th>
              <th scope="col">Rol</th>
              <th scope="col">Contacto</th>
              <th scope="col">Estado</th>
              <th scope="col"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td data-label="Empleado" className="cell-head">
                  <span className="row-title">{nombreCompleto(u)}</span>
                  <span className="row-sub">{u.username}{u.is_admin && ' · administrador'}</span>
                </td>
                <td data-label="Área">{u.area ? u.area.iniciales : <span className="muted">Sin área</span>}</td>
                <td data-label="Rol">{u.rol ? u.rol.role_name : <span className="muted">Sin rol</span>}</td>
                <td data-label="Contacto" className="break">
                  {u.email}
                  {u.contacto && <span className="row-sub num">{u.contacto}</span>}
                </td>
                <td data-label="Estado">
                  <span className={`tag ${u.is_active ? 'tag-activo' : 'tag-inactivo'}`}>{u.is_active ? 'Activo' : 'Inactivo'}</span>
                </td>
                <td className="actions">
                  <Link to={`/empleados/${u.id}/editar`} state={drawerLink} className="btn btn-small">
                    Editar<span className="sr-only"> {nombreCompleto(u)}</span>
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

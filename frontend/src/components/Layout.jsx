import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { nombreCompleto } from '../api'
import { useAuth } from '../auth.jsx'

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  async function handleLogout() {
    await logout()
    navigate('/login')
  }

  return (
    <>
      <a href="#contenido" className="skip-link">Saltar al contenido</a>
      <header className="topbar">
        <div className="topbar-inner">
          <span className="app-name">Biométrico SAE</span>
          <nav aria-label="Principal" className={user.is_admin ? 'nav-admin' : undefined}>
            <NavLink to="/timbrar">Timbrar</NavLink>
            <NavLink to="/registros">{user.is_admin ? 'Registros' : 'Mis registros'}</NavLink>
            {user.is_admin && (
              <>
                <NavLink to="/empleados">Empleados</NavLink>
                <NavLink to="/horarios">Horarios</NavLink>
                <NavLink to="/areas">Áreas</NavLink>
                <NavLink to="/roles">Roles</NavLink>
              </>
            )}
          </nav>
          <div className="session">
            <span className="session-user">{nombreCompleto(user)}</span>
            <button type="button" className="btn btn-on-dark" onClick={handleLogout}>Cerrar sesión</button>
          </div>
        </div>
      </header>
      <main id="contenido" className="container">
        <Outlet />
      </main>
    </>
  )
}

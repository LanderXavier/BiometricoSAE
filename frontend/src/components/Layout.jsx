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
            {user.is_admin && <NavLink to="/inicio">Inicio</NavLink>}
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
            <NavLink to="/cuenta" className="session-user">{nombreCompleto(user)}</NavLink>
            <NavLink to="/cuenta" className="btn btn-on-dark btn-cuenta">Mi cuenta</NavLink>
            <button type="button" className="btn btn-logout" onClick={handleLogout}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l-5-5 5-5M5 12h11" /></svg>
              Cerrar sesión
            </button>
          </div>
        </div>
      </header>
      <main id="contenido" className="container">
        <Outlet />
      </main>
    </>
  )
}

import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { disablePush } from '../push'
import NotificationsBell from './NotificationsBell.jsx'
import useClickOutside from './useClickOutside.js'

// Botón con las iniciales: en celular ocupa poco y agrupa Mi cuenta y Cerrar sesión en un menú
function AccountMenu({ user, onLogout }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useClickOutside(ref, open, () => setOpen(false))
  const iniciales = `${user.nombres[0] || ''}${user.apellidos[0] || ''}`.toUpperCase()

  return (
    <div className="cuenta" ref={ref}>
      <button type="button" className="cuenta-btn" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="cuenta-menu">
        <span className="avatar" aria-hidden="true">{iniciales}</span>
        <span className="cuenta-nombre">{fullName(user)}</span>
        <span className="sr-only">Menú de cuenta</span>
        <svg className="cuenta-flecha" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 8l5 5 5-5" /></svg>
      </button>
      {open && (
        <div id="cuenta-menu" className="cuenta-menu">
          <div className="cuenta-quien">
            <p className="row-title">{fullName(user)}</p>
            <p className="small muted">{user.username}{user.area && ` · ${user.area.iniciales}`}</p>
          </div>
          <Link to="/cuenta" className="cuenta-opcion" onClick={() => setOpen(false)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></svg>
            Mi cuenta
          </Link>
          <button type="button" className="cuenta-opcion cuenta-salir" onClick={onLogout}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l-5-5 5-5M5 12h11" /></svg>
            Cerrar sesión
          </button>
        </div>
      )}
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const navRef = useRef(null)

  // En celular el menú es una fila que se desliza: la sección actual siempre queda a la vista
  useEffect(() => {
    navRef.current?.querySelector('a.active')?.scrollIntoView({ block: 'nearest', inline: 'center' })
  }, [pathname])

  async function handleLogout() {
    // Antes de salir: este dispositivo deja de recibir los avisos de esta cuenta
    await disablePush().catch(() => {})
    await logout()
    navigate('/login')
  }

  return (
    <>
      <a href="#contenido" className="skip-link">Saltar al contenido</a>
      <header className="topbar">
        <div className="topbar-inner">
          <NotificationsBell />
          <span className="app-name">Biométrico SAE</span>
          <nav aria-label="Principal" ref={navRef}>
            {user.is_admin && <NavLink to="/inicio">Inicio</NavLink>}
            {user.username !== 'admin' && <NavLink to="/timbrar">Timbrar</NavLink>}
            <NavLink to="/registros">{user.is_admin ? 'Registros' : 'Mis registros'}</NavLink>
            <NavLink to="/actividades">Actividades</NavLink>
            <NavLink to="/permisos">Permisos</NavLink>
            {user.is_admin && (
              <>
                <NavLink to="/empleados">Empleados</NavLink>
                <NavLink to="/horarios">Horarios</NavLink>
                <NavLink to="/areas">Áreas</NavLink>
                <NavLink to="/roles">Roles</NavLink>
              </>
            )}
          </nav>
          <AccountMenu user={user} onLogout={handleLogout} />
        </div>
      </header>
      <main id="contenido" className="container">
        <Outlet />
      </main>
    </>
  )
}

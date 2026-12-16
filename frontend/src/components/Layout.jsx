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

// Iconos de la barra de abajo (celular)
const ICONS = {
  inicio: <path d="M4 11l8-7 8 7v9a1 1 0 0 1-1 1h-5v-6h-4v6H5a1 1 0 0 1-1-1z" />,
  timbrar: <><circle cx="12" cy="13" r="8" /><path d="M12 9v4l2.5 2.5M10 2h4" /></>,
  registros: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M9 8h6M9 12h6M9 16h4" /></>,
  actividades: <path d="M4 6l2 2 3-3M4 13l2 2 3-3M12 7h8M12 14h8M4 20h16" />,
  permisos: <><path d="M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M14 3v5h5M9 15l2 2 4-4" /></>,
  mas: <path d="M5 7h14M5 12h14M5 17h14" />,
}
const Icon = ({ name }) => <svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>

// Celular: barra fija abajo con lo de todos los días; lo de administración va en "Más"
function TabBar({ user }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const { pathname } = useLocation()
  useClickOutside(ref, open, () => setOpen(false))
  useEffect(() => setOpen(false), [pathname])

  const tabs = [
    user.is_admin && ['/inicio', 'Inicio', 'inicio'],
    user.username !== 'admin' && ['/timbrar', 'Timbrar', 'timbrar'],
    ['/registros', 'Registros', 'registros'],
    ['/actividades', 'Actividades', 'actividades'],
    ['/permisos', 'Permisos', 'permisos'],
  ].filter(Boolean)
  const more = user.is_admin ? [['/empleados', 'Empleados'], ['/horarios', 'Horarios'], ['/areas', 'Áreas'], ['/roles', 'Roles']] : []
  const inMore = more.some(([to]) => pathname.startsWith(to))

  return (
    <nav className="tabbar" aria-label="Principal" ref={ref}>
      {tabs.map(([to, label, icon]) => (
        <NavLink key={to} to={to} className="tab"><Icon name={icon} />{label}</NavLink>
      ))}
      {more.length > 0 && (
        <>
          <button type="button" className={`tab${inMore ? ' active' : ''}`} aria-expanded={open} aria-controls="tab-mas" onClick={() => setOpen(!open)}>
            <Icon name="mas" />Más
          </button>
          {open && (
            <div id="tab-mas" className="tab-mas">
              {more.map(([to, label]) => <NavLink key={to} to={to} className="cuenta-opcion">{label}</NavLink>)}
            </div>
          )}
        </>
      )}
    </nav>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const navRef = useRef(null)
  // ¿Quedan opciones escondidas a la izquierda o a la derecha? Ahí se muestra una flecha
  const [edges, setEdges] = useState({ left: false, right: false })

  useEffect(() => {
    const nav = navRef.current
    const update = () => setEdges({
      left: nav.scrollLeft > 4,
      right: nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4,
    })
    update()
    nav.addEventListener('scroll', update, { passive: true })
    const observer = new ResizeObserver(update)
    observer.observe(nav)
    return () => { nav.removeEventListener('scroll', update); observer.disconnect() }
  }, [])

  const slide = (dir) => navRef.current.scrollBy({ left: dir * navRef.current.clientWidth * 0.6, behavior: 'smooth' })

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
          <div className="nav-wrap">
          {/* Solo ayuda visual para el dedo: con teclado se llega a todos los enlaces con Tab */}
          {edges.left && (
            <button type="button" className="nav-flecha nav-flecha-izq" tabIndex={-1} aria-hidden="true" onClick={() => slide(-1)}>
              <svg viewBox="0 0 20 20"><path d="M12 5l-5 5 5 5" /></svg>
            </button>
          )}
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
          {edges.right && (
            <button type="button" className="nav-flecha nav-flecha-der" tabIndex={-1} aria-hidden="true" onClick={() => slide(1)}>
              <svg viewBox="0 0 20 20"><path d="M8 5l5 5-5 5" /></svg>
            </button>
          )}
          </div>
          <AccountMenu user={user} onLogout={handleLogout} />
        </div>
      </header>
      <main id="contenido" className="container">
        <Outlet />
      </main>
      <TabBar user={user} />
    </>
  )
}

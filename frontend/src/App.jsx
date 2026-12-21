import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth.jsx'
import Drawer from './components/Drawer.jsx'
import Layout from './components/Layout.jsx'
import Login from './pages/Login.jsx'
import Punch from './pages/Punch.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Account from './pages/Account.jsx'
import Records from './pages/Records.jsx'
import Activities from './pages/Activities.jsx'
import { ActivityEditForm, MissedDayForm } from './pages/ActivityForm.jsx'
import { PunchPendingForm, PunchSalidaForm } from './pages/PunchActivities.jsx'
import Permissions from './pages/Permissions.jsx'
import PermissionForm from './pages/PermissionForm.jsx'
import Users from './pages/Users.jsx'
import UserForm from './pages/UserForm.jsx'
import Schedules from './pages/Schedules.jsx'
import ScheduleForm from './pages/ScheduleForm.jsx'
import { CatalogForm, CatalogList } from './pages/Catalog.jsx'

function PrivateRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <p className="page-loading" role="status">Cargando…</p>
  return user ? children : <Navigate to="/login" replace />
}

// Pantallas de datos maestros: solo el administrador entra; el empleado vuelve a Timbrar
function AdminRoute({ children }) {
  const { user } = useAuth()
  return user.is_admin ? children : <Navigate to="/timbrar" replace />
}

const admin = (el) => <AdminRoute>{el}</AdminRoute>

// El admin entra a su resumen del día; el empleado, directo a timbrar
function Home() {
  const { user } = useAuth()
  return <Navigate to={user.is_admin ? '/inicio' : '/timbrar'} replace />
}

// La cuenta admin del sistema no es una persona: no timbra
// shortcut: 'admin' fijo; si se cambia ADMIN_USERNAME hay que cambiarlo aquí y en Layout
function PunchRoute({ children }) {
  const { user } = useAuth()
  if (user.username === 'admin') return <Navigate to="/inicio" replace />
  return children ?? <Punch />
}

const FORMS = {
  '/empleados/nuevo': <UserForm />,
  '/empleados/:id/editar': <UserForm />,
  '/horarios/nuevo': <ScheduleForm />,
  '/horarios/:id/editar': <ScheduleForm />,
  '/areas/nueva': <CatalogForm tipo="areas" />,
  '/areas/:id/editar': <CatalogForm tipo="areas" />,
  '/roles/nuevo': <CatalogForm tipo="roles" />,
  '/roles/:id/editar': <CatalogForm tipo="roles" />,
  '/permisos/nuevo': <PermissionForm />,
  '/permisos/:id/editar': <PermissionForm />,
  '/actividades/:id/editar': <ActivityEditForm />,
  '/actividades/sin-timbrar/:fecha': <MissedDayForm />,
  '/timbrar/salida': <PunchSalidaForm />,
  '/timbrar/pendiente/:id/actividades': <PunchPendingForm />,
}

// Formularios que también abre el empleado; los de Timbrar solo si no es la cuenta admin
const FOR_EVERYONE = [
  '/permisos/nuevo', '/permisos/:id/editar',
  '/actividades/:id/editar', '/actividades/sin-timbrar/:fecha',
]
const FOR_PUNCH = ['/timbrar/salida', '/timbrar/pendiente/:id/actividades']
const guard = (path, el) => {
  if (FOR_EVERYONE.includes(path)) return el
  if (FOR_PUNCH.includes(path)) return <PunchRoute>{el}</PunchRoute>
  return admin(el)
}

export default function App() {
  const location = useLocation()
  // Si el formulario se abrió desde otra página, esa página queda de fondo y el formulario va en el panel lateral.
  // Abierto directo (enlace pegado o recarga sin fondo), el formulario se muestra como página completa.
  const background = location.state?.background
  const page = background || location

  return (
    <>
      {/* La key recarga la página de fondo al guardar (nueva navegación), pero no al abrir el panel */}
      <Routes location={page} key={page.key}>
        <Route path="/login" element={<Login />} />
        <Route element={<PrivateRoute><Layout /></PrivateRoute>}>
          <Route path="/" element={<Home />} />
          <Route path="/inicio" element={admin(<Dashboard />)} />
          <Route path="/cuenta" element={<Account />} />
          <Route path="/timbrar" element={<PunchRoute />} />
          <Route path="/registros" element={<Records />} />
          <Route path="/actividades" element={<Activities />} />
          <Route path="/permisos" element={<Permissions />} />
          <Route path="/empleados" element={admin(<Users />)} />
          <Route path="/horarios" element={admin(<Schedules />)} />
          <Route path="/areas" element={admin(<CatalogList tipo="areas" />)} />
          <Route path="/roles" element={admin(<CatalogList tipo="roles" />)} />
          {Object.entries(FORMS).map(([path, form]) => <Route key={path} path={path} element={guard(path, form)} />)}
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>

      {background && (
        <Routes>
          {Object.entries(FORMS).map(([path, form]) => (
            <Route key={path} path={path} element={<PrivateRoute>{guard(path, <Drawer>{form}</Drawer>)}</PrivateRoute>} />
          ))}
        </Routes>
      )}
    </>
  )
}

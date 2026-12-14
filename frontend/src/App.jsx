import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth.jsx'
import Drawer from './components/Drawer.jsx'
import Layout from './components/Layout.jsx'
import Login from './pages/Login.jsx'
import Timbrar from './pages/Timbrar.jsx'
import Inicio from './pages/Inicio.jsx'
import Cuenta from './pages/Cuenta.jsx'
import Registros from './pages/Registros.jsx'
import Permisos from './pages/Permisos.jsx'
import PermisoForm from './pages/PermisoForm.jsx'
import Users from './pages/Users.jsx'
import UserForm from './pages/UserForm.jsx'
import Horarios from './pages/Horarios.jsx'
import HorarioForm from './pages/HorarioForm.jsx'
import { CatalogoForm, CatalogoList } from './pages/Catalogo.jsx'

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

const FORMS = {
  '/empleados/nuevo': <UserForm />,
  '/empleados/:id/editar': <UserForm />,
  '/horarios/nuevo': <HorarioForm />,
  '/horarios/:id/editar': <HorarioForm />,
  '/areas/nueva': <CatalogoForm tipo="areas" />,
  '/areas/:id/editar': <CatalogoForm tipo="areas" />,
  '/roles/nuevo': <CatalogoForm tipo="roles" />,
  '/roles/:id/editar': <CatalogoForm tipo="roles" />,
  '/permisos/nuevo': <PermisoForm />,
  '/permisos/:id/editar': <PermisoForm />,
}

// Formularios que también abre el empleado; el resto es solo del admin
const PARA_TODOS = ['/permisos/nuevo', '/permisos/:id/editar']
const guard = (path, el) => (PARA_TODOS.includes(path) ? el : admin(el))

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
          <Route path="/inicio" element={admin(<Inicio />)} />
          <Route path="/cuenta" element={<Cuenta />} />
          <Route path="/timbrar" element={<Timbrar />} />
          <Route path="/registros" element={<Registros />} />
          <Route path="/permisos" element={<Permisos />} />
          <Route path="/empleados" element={admin(<Users />)} />
          <Route path="/horarios" element={admin(<Horarios />)} />
          <Route path="/areas" element={admin(<CatalogoList tipo="areas" />)} />
          <Route path="/roles" element={admin(<CatalogoList tipo="roles" />)} />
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

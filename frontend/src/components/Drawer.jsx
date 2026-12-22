import { createContext, useContext, useEffect, useId, useRef } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

// Los formularios se abren en un panel lateral sobre la página desde la que se pidieron.
// La página de fondo viaja en location.state.background (ver App.jsx).
const DrawerContext = createContext(null)

export function useDrawer() {
  return useContext(DrawerContext)
}

// Se pasa como state={...} en los enlaces que abren un formulario
export function useDrawerLink() {
  return { background: useLocation() }
}

export default function Drawer({ children, onClose }) {
  const ref = useRef(null)
  const navigate = useNavigate()
  const location = useLocation()
  const background = location.state?.background
  const titleId = useId()

  // <dialog> modal: atrapa el foco, bloquea el fondo y se cierra con Esc
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = '' }
  }, [])

  // Sin mensaje: cancelar, vuelve atrás. Con mensaje o datos: vuelve al fondo y lo recarga.
  function close(message, to, extra) {
    if (onClose) onClose()
    if (message || to || extra) {
      navigate(to || (background?.pathname + background?.search) || '/', {
        replace: true,
        state: { ...extra, ...(message !== undefined ? { message } : {}) },
      })
    } else if (background) {
      navigate(-1)
    }
  }

  function handleCancel(e) {
    e.preventDefault()
    close()
  }

  // Un clic en la zona oscura (fuera del panel) cierra. Tiene que empezar ahí también: al seleccionar texto
  // arrastrando y soltar fuera del panel, el navegador lo cuenta como clic en la zona oscura y se perdía el formulario
  const pressedOutside = useRef(false)
  function handleClick(e) {
    if (e.target === ref.current && pressedOutside.current) close()
  }

  return (
    <DrawerContext.Provider value={{ close, titleId }}>
      <dialog ref={ref} className="drawer" aria-labelledby={titleId} onCancel={handleCancel} onClick={handleClick}
        onPointerDown={(e) => { pressedOutside.current = e.target === ref.current }}>
        <div className="drawer-body">
          <button type="button" className="drawer-close" onClick={() => close()} aria-label="Cerrar">
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" /></svg>
          </button>
          {children}
        </div>
      </dialog>
    </DrawerContext.Provider>
  )
}

// Título del formulario: en el panel va como encabezado del panel; como página, con enlace de regreso
export function FormHeader({ title, meta, back, backText = 'Volver' }) {
  const drawer = useDrawer()
  if (drawer) {
    return (
      <div className="drawer-header">
        <h2 id={drawer.titleId}>{title}</h2>
        {meta && <p className="page-meta num">{meta}</p>}
      </div>
    )
  }
  return (
    <>
      <Link to={back} className="back">{backText}</Link>
      <div className="page-header">
        <div>
          <h1>{title}</h1>
          {meta && <p className="page-meta num">{meta}</p>}
        </div>
      </div>
    </>
  )
}

export function CancelButton({ to }) {
  const drawer = useDrawer()
  if (drawer) return <button type="button" className="btn" onClick={() => drawer.close()}>Cancelar</button>
  return <Link to={to} className="btn">Cancelar</Link>
}

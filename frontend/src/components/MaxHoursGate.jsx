import { CancelButton } from './Drawer.jsx'
import { Loading } from './Status.jsx'

// Espera el máximo de horas del día; con permiso de día completo no hay actividades que registrar
export default function MaxHoursGate({ max, cancelTo, children }) {
  if (max === null) return <Loading text="Revisando tus permisos de ese día…" />
  if (max > 0) return children
  return (
    <div className="panel form">
      <p>Ese día tienes permiso aprobado por toda la jornada: no hay actividades que registrar.</p>
      <div className="form-actions">
        <CancelButton to={cancelTo} />
      </div>
    </div>
  )
}

// Estados comunes de las vistas que cargan datos
export function Loading({ text = 'Cargando…' }) {
  return <p className="state" role="status">{text}</p>
}

export function ErrorMessage({ text, onRetry }) {
  return (
    <div className="alert alert-error" role="alert">
      <span>{text}</span>
      {onRetry && <button type="button" className="btn btn-small" onClick={onRetry}>Reintentar</button>}
    </div>
  )
}

export function Empty({ children }) {
  return <div className="state state-empty">{children}</div>
}

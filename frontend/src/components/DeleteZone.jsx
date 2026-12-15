import { useState } from 'react'

// Botón "Eliminar" con confirmación en línea. onDelete hace la petición; si falla, el formulario muestra el error.
export default function DeleteZone({ label, question, onDelete, disabled }) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)

  async function run() {
    setBusy(true)
    try {
      await onDelete()
    } catch {
      setBusy(false)
      setConfirming(false)
    }
  }

  return (
    <div className="zona-eliminar">
      {!confirming ? (
        <button type="button" className="btn btn-danger btn-icon" onClick={() => setConfirming(true)} disabled={disabled || busy}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" /></svg>
          {label}
        </button>
      ) : (
        <div className="confirmar" role="alert">
          <p>{question} No se puede deshacer.</p>
          <div className="confirmar-acciones">
            <button type="button" className="btn btn-danger-solid" onClick={run} disabled={busy}>{busy ? 'Eliminando…' : 'Sí, eliminar'}</button>
            <button type="button" className="btn" onClick={() => setConfirming(false)} disabled={busy}>No</button>
          </div>
        </div>
      )}
    </div>
  )
}

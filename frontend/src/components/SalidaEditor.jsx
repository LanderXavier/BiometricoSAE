import { useState } from 'react'
import api, { formatHora, getErrorMessage } from '../api'

// El admin pone la hora real de salida (horas extra avisadas o una salida mal cerrada)
export default function SalidaEditor({ registro, onSaved, label = 'Corregir' }) {
  const [open, setOpen] = useState(false)
  const [hora, setHora] = useState(formatHora(registro.salida) || '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const id = `salida-${registro.id}`

  async function guardar(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const res = await api.put(`/biometrico/${registro.id}/salida`, { salida: hora })
      setOpen(false)
      onSaved(res.data)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  if (!open) {
    return <button type="button" className="btn btn-small" onClick={() => setOpen(true)}>{label}</button>
  }
  return (
    <form className="salida-editor" onSubmit={guardar}>
      <label htmlFor={id} className="sr-only">Hora real de salida</label>
      <input id={id} type="time" value={hora} onChange={(e) => setHora(e.target.value)} required autoFocus
        aria-invalid={error ? 'true' : undefined} aria-describedby={error ? `${id}-error` : undefined} />
      <button type="submit" className="btn btn-small btn-primary" disabled={saving}>{saving ? 'Guardando…' : 'Guardar'}</button>
      <button type="button" className="btn btn-small" onClick={() => setOpen(false)}>Cancelar</button>
      {error && <p id={`${id}-error`} className="field-error">{error}</p>}
    </form>
  )
}

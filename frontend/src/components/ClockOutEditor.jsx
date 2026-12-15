import { useState } from 'react'
import api, { formatTime, getErrorMessage } from '../api'

// El admin pone la hora real de salida (horas extra avisadas o una salida mal cerrada)
export default function ClockOutEditor({ registro: record, onSaved, label = 'Corregir' }) {
  const [open, setOpen] = useState(false)
  const [time, setTime] = useState(formatTime(record.salida) || '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const id = `salida-${record.id}`

  async function save(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const res = await api.put(`/biometrico/${record.id}/salida`, { salida: time })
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
    <form className="salida-editor" onSubmit={save}>
      <label htmlFor={id} className="sr-only">Hora real de salida</label>
      <input id={id} type="time" value={time} onChange={(e) => setTime(e.target.value)} required autoFocus
        aria-invalid={error ? 'true' : undefined} aria-describedby={error ? `${id}-error` : undefined} />
      <button type="submit" className="btn btn-small btn-primary" disabled={saving}>{saving ? 'Guardando…' : 'Guardar'}</button>
      <button type="button" className="btn btn-small" onClick={() => setOpen(false)}>Cancelar</button>
      {error && <p id={`${id}-error`} className="field-error">{error}</p>}
    </form>
  )
}

import { useState } from 'react'
import { getErrorMessage } from '../api'

const empty = () => ({ descripcion: '', horas: '' })

// Lista de actividades del día: mínimo una y, entre todas, no más de `max` horas (jornada menos permisos)
// initial: actividades ya guardadas, para corregirlas; onCancel muestra el botón Cancelar
export default function ActivitiesForm({ id, max, submitLabel, onSubmit, initial, onCancel }) {
  const [rows, setRows] = useState(initial?.length ? initial.map((a) => ({ descripcion: a.descripcion, horas: String(a.horas) })) : [empty()])
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const total = rows.reduce((sum, r) => sum + (Number(r.horas) || 0), 0)
  const over = total > max + 0.001

  const change = (i, field, value) => setRows(rows.map((r, j) => (j === i ? { ...r, [field]: value } : r)))

  async function submit(e) {
    e.preventDefault()
    if (over) return setError(`Las actividades suman ${total} h y el máximo es ${max} h.`)
    setSending(true)
    setError('')
    try {
      await onSubmit(rows.map((r) => ({ descripcion: r.descripcion.trim(), horas: Number(r.horas) })))
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <form className="actividades-form" onSubmit={submit}>
      <fieldset>
        <legend>¿Qué hiciste? <span className="muted">(máximo {max} h en total)</span></legend>
        {rows.map((r, i) => (
          <div key={i} className="actividad-fila">
            <div className="field">
              <label htmlFor={`${id}-desc-${i}`}>Actividad {i + 1}</label>
              <input id={`${id}-desc-${i}`} value={r.descripcion} required minLength={3} maxLength={300}
                onChange={(e) => change(i, 'descripcion', e.target.value)} placeholder="Ej.: Revisión de expedientes" />
            </div>
            <div className="field actividad-horas">
              <label htmlFor={`${id}-horas-${i}`}>Horas</label>
              <input id={`${id}-horas-${i}`} type="number" inputMode="decimal" min="0.25" max={max} step="0.25" required
                value={r.horas} onChange={(e) => change(i, 'horas', e.target.value)} />
            </div>
            {rows.length > 1 && (
              <button type="button" className="btn btn-small actividad-quitar" onClick={() => setRows(rows.filter((_, j) => j !== i))}
                aria-label={`Quitar actividad ${i + 1}`}>Quitar</button>
            )}
          </div>
        ))}
        <button type="button" className="btn btn-small" onClick={() => setRows([...rows, empty()])}>+ Agregar actividad</button>
        <p className={over ? 'field-error' : 'hint'} aria-live="polite">Total: <span className="num">{total}</span> de {max} h</p>
      </fieldset>
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      <button type="submit" className="btn btn-primary btn-timbrar" disabled={sending || over}>
        {sending ? 'Guardando…' : submitLabel}
      </button>
      {onCancel && <button type="button" className="btn btn-timbrar actividades-cancelar" onClick={onCancel}>Cancelar</button>}
    </form>
  )
}

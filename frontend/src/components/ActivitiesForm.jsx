import { useState } from 'react'
import { getErrorMessage } from '../api'
import { CancelButton } from './Drawer.jsx'

const empty = () => ({ descripcion: '', horas: '', productos_entregados: '', anexos: '' })

// Lista de actividades del día: mínimo una y, entre todas, no más de `max` horas (jornada menos permisos)
// initial: actividades ya guardadas, para corregirlas
export default function ActivitiesForm({ id, max, submitLabel, onSubmit, initial, cancelTo, children }) {
  const [rows, setRows] = useState(initial?.length ? initial.map((a) => ({
    descripcion: a.descripcion,
    horas: String(a.horas),
    productos_entregados: a.productos_entregados == null ? '' : String(a.productos_entregados),
    anexos: a.anexos ?? '',
  })) : [empty()])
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
      await onSubmit(rows.map((r) => ({
        descripcion: r.descripcion.trim(),
        horas: Number(r.horas),
        productos_entregados: r.productos_entregados === '' ? null : Number(r.productos_entregados),
        anexos: r.anexos.trim() || null,
      })))
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <form className="panel form actividades-form" onSubmit={submit}>
      {children}
      <fieldset>
        <legend>¿Qué hiciste? <span className="muted">(máximo {max} h en total)</span></legend>
        {rows.map((r, i) => (
          <div key={i} className="actividad-fila">
            <div className="field actividad-desc">
              <label htmlFor={`${id}-desc-${i}`}>Actividad {i + 1}</label>
              <input id={`${id}-desc-${i}`} value={r.descripcion} required minLength={3} maxLength={300}
                onChange={(e) => change(i, 'descripcion', e.target.value)} placeholder="Ej.: Revisión de expedientes" />
            </div>
            <div className="field actividad-horas">
              <label htmlFor={`${id}-horas-${i}`}>Horas</label>
              <input id={`${id}-horas-${i}`} type="number" inputMode="decimal" min="0.25" max={max} step="0.25" required
                value={r.horas} onChange={(e) => change(i, 'horas', e.target.value)} />
            </div>
            <div className="actividad-opcionales">
              <div className="field">
                <label htmlFor={`${id}-productos-${i}`}>N.º de productos entregados <span className="muted">(opcional)</span></label>
                <input id={`${id}-productos-${i}`} type="number" inputMode="numeric" min="0" step="1"
                  value={r.productos_entregados} onChange={(e) => change(i, 'productos_entregados', e.target.value)}
                  placeholder="Ej.: 3" />
              </div>
              <div className="field">
                <label htmlFor={`${id}-anexos-${i}`}>Anexos (verificables) <span className="muted">(opcional)</span></label>
                <input id={`${id}-anexos-${i}`} value={r.anexos} maxLength={300}
                  onChange={(e) => change(i, 'anexos', e.target.value)} placeholder="Ej.: Informe N.º 12, certificado" />
              </div>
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
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={sending || over}>
          {sending ? 'Guardando…' : submitLabel}
        </button>
        <CancelButton to={cancelTo} />
      </div>
    </form>
  )
}

import { useState } from 'react'
import api, { getErrorMessage, nombreCompleto } from '../api'
import { useAuth } from '../auth.jsx'

const VACIO = { actual: '', nueva: '', repetir: '' }

export default function Cuenta() {
  const { user } = useAuth()
  const [form, setForm] = useState(VACIO)
  const [error, setError] = useState('')
  const [ok, setOk] = useState(false)
  const [saving, setSaving] = useState(false)

  const set = (e) => { setForm({ ...form, [e.target.name]: e.target.value }); setOk(false) }
  const noCoinciden = form.repetir && form.nueva !== form.repetir

  async function handleSubmit(e) {
    e.preventDefault()
    if (noCoinciden) return
    setSaving(true)
    setError('')
    try {
      await api.post('/auth/password', { actual: form.actual, nueva: form.nueva })
      setForm(VACIO)
      setOk(true)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Mi cuenta</h1>
          <p className="page-meta">{nombreCompleto(user)} · {user.username}</p>
        </div>
      </div>

      <form className="panel form" onSubmit={handleSubmit} noValidate>
        <h2>Cambiar contraseña</h2>
        {ok && <div className="alert alert-success" role="status">Listo, tu contraseña se cambió. Úsala la próxima vez que ingreses.</div>}
        {error && <div className="alert alert-error" role="alert">{error}</div>}

        <div className="field">
          <label htmlFor="actual">Contraseña actual</label>
          <input id="actual" name="actual" type="password" autoComplete="current-password" value={form.actual} onChange={set} required />
        </div>
        <div className="field-row">
          <div className="field">
            <label htmlFor="nueva">Contraseña nueva</label>
            <input id="nueva" name="nueva" type="password" autoComplete="new-password" minLength={8} maxLength={72}
              value={form.nueva} onChange={set} required aria-describedby="nueva-hint" />
            <p id="nueva-hint" className="hint">Mínimo 8 caracteres.</p>
          </div>
          <div className="field">
            <label htmlFor="repetir">Repite la contraseña nueva</label>
            <input id="repetir" name="repetir" type="password" autoComplete="new-password" value={form.repetir} onChange={set} required
              aria-invalid={noCoinciden ? 'true' : undefined} aria-describedby={noCoinciden ? 'repetir-error' : undefined} />
            {noCoinciden && <p id="repetir-error" className="field-error">No coincide con la contraseña nueva.</p>}
          </div>
        </div>
        <p className="hint">Al cambiarla se cierran tus sesiones en otros equipos. En este sigues conectado.</p>
        <div className="form-actions">
          <button type="submit" className="btn btn-primary"
            disabled={saving || !form.actual || form.nueva.length < 8 || form.nueva !== form.repetir}>
            {saving ? 'Guardando…' : 'Cambiar contraseña'}
          </button>
        </div>
      </form>
    </>
  )
}

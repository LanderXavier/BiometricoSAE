import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { formatHora, getErrorMessage, nombreCompleto } from '../api'
import { useAuth } from '../auth.jsx'
import { CancelButton, FormHeader, useDrawer } from '../components/Drawer.jsx'
import Opciones from '../components/Opciones.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const VACIO = { fecha: '', tipo: 'dia', hora_desde: '', hora_hasta: '', motivo: '' }
const TIPOS = [
  ['dia', 'Día completo', 'No vienes en todo el día'],
  ['horas', 'Unas horas', 'Sales un rato y vuelves'],
]

// Fecha local de hoy en YYYY-MM-DD, para no dejar elegir días pasados
function hoyISO() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function PermisoForm() {
  const { id } = useParams()
  const isEdit = Boolean(id)
  const { user } = useAuth()
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [form, setForm] = useState(VACIO)
  const [permiso, setPermiso] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(isEdit)
  const [saving, setSaving] = useState(false)
  const [confirmar, setConfirmar] = useState(false)
  const porHoras = form.tipo === 'horas'

  useEffect(() => {
    if (!isEdit) return
    // No hay GET por id: la lista ya trae todo lo que el usuario puede ver
    api.get('/permisos')
      .then((res) => {
        const p = res.data.find((x) => String(x.id) === id)
        if (!p) return setError('No se encontró el permiso.')
        setPermiso(p)
        setForm({
          fecha: p.fecha, tipo: p.hora_desde ? 'horas' : 'dia', motivo: p.motivo,
          hora_desde: formatHora(p.hora_desde), hora_hasta: formatHora(p.hora_hasta),
        })
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id, isEdit])

  const set = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  function terminar(message) {
    if (drawer) drawer.close(message)
    else navigate('/permisos', { state: { message } })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!form.fecha) return setError('Elige la fecha del permiso.')
    if (porHoras && (!form.hora_desde || !form.hora_hasta)) return setError('Indica desde y hasta qué hora.')
    if (porHoras && form.hora_desde >= form.hora_hasta) return setError('La hora de fin debe ser después de la de inicio.')
    if (form.motivo.trim().length < 3) return setError('Cuéntanos el motivo del permiso.')
    const data = {
      fecha: form.fecha,
      hora_desde: porHoras ? form.hora_desde : null,
      hora_hasta: porHoras ? form.hora_hasta : null,
      motivo: form.motivo,
    }
    setSaving(true)
    setError('')
    try {
      if (isEdit) await api.put(`/permisos/${id}`, data)
      else await api.post('/permisos', data)
      terminar(isEdit ? 'Permiso actualizado. Los administradores ya saben del cambio.' : 'Permiso enviado. Te avisaremos cuando un administrador lo revise.')
    } catch (err) {
      setError(getErrorMessage(err))
      setSaving(false)
    }
  }

  async function eliminar() {
    setSaving(true)
    setError('')
    try {
      await api.delete(`/permisos/${id}`)
      terminar('Permiso eliminado.')
    } catch (err) {
      setError(getErrorMessage(err))
      setSaving(false)
      setConfirmar(false)
    }
  }

  if (loading) return <Loading text="Cargando permiso…" />

  // Solo el dueño edita y solo mientras está pendiente; eliminar puede el dueño o un admin
  const esMio = !isEdit || permiso?.user.id === user.id
  const editable = !isEdit || (esMio && permiso?.estado === 'pendiente')
  const puedeEliminar = isEdit && permiso && (esMio || user.is_admin)
  const meta = !isEdit ? 'Lo revisa cualquier administrador'
    : !permiso ? undefined
    : !esMio ? `De ${nombreCompleto(permiso.user)} · ${permiso.estado}`
    : editable ? 'Puedes cambiarlo mientras está pendiente' : `Ya fue ${permiso.estado}: solo puedes eliminarlo`

  return (
    <>
      <FormHeader title={!isEdit ? 'Pedir permiso' : editable ? 'Editar permiso' : 'Permiso'} meta={meta} back="/permisos" backText="Volver a permisos" />
      <form className="panel form" onSubmit={handleSubmit} noValidate>
        {error && <ErrorMessage text={error} />}

        <fieldset className="form-grupo" disabled={!editable}>
          <Opciones name="tipo" legend="¿Cuánto tiempo?" value={form.tipo} opciones={TIPOS}
            onChange={(tipo) => setForm({ ...form, tipo })} />

          <div className="field">
            <label htmlFor="fecha">Fecha</label>
            <input id="fecha" name="fecha" type="date" min={editable ? hoyISO() : undefined} value={form.fecha} onChange={set} required />
          </div>

          {porHoras && (
            <div className="field-row">
              <div className="field">
                <label htmlFor="hora_desde">Desde</label>
                <input id="hora_desde" name="hora_desde" type="time" value={form.hora_desde} onChange={set} required />
              </div>
              <div className="field">
                <label htmlFor="hora_hasta">Hasta</label>
                <input id="hora_hasta" name="hora_hasta" type="time" value={form.hora_hasta} onChange={set} required />
              </div>
            </div>
          )}

          <div className="field">
            <label htmlFor="motivo">Motivo</label>
            <textarea id="motivo" name="motivo" rows={3} maxLength={300} value={form.motivo} onChange={set} required
              placeholder="Ej.: cita médica en el IESS" aria-describedby="motivo-ayuda" />
            <p id="motivo-ayuda" className="hint num">{form.motivo.length}/300</p>
          </div>
        </fieldset>

        {puedeEliminar && (
          <div className="zona-eliminar">
            {!confirmar ? (
              <button type="button" className="btn btn-danger btn-icon" onClick={() => setConfirmar(true)} disabled={saving}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" /></svg>
                Eliminar permiso
              </button>
            ) : (
              <div className="confirmar" role="alert">
                <p>¿Eliminar este permiso? No se puede deshacer.</p>
                <div className="confirmar-acciones">
                  <button type="button" className="btn btn-danger-solid" onClick={eliminar} disabled={saving}>{saving ? 'Eliminando…' : 'Sí, eliminar'}</button>
                  <button type="button" className="btn" onClick={() => setConfirmar(false)} disabled={saving}>No</button>
                </div>
              </div>
            )}
          </div>
        )}

        <div className="form-actions">
          {editable && (
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Guardando…' : isEdit ? 'Guardar cambios' : 'Enviar permiso'}
            </button>
          )}
          <CancelButton to="/permisos" />
        </div>
      </form>
    </>
  )
}

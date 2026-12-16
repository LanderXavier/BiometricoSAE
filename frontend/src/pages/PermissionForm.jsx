import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { downloadFile, formatTime, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { CancelButton, FormHeader, useDrawer } from '../components/Drawer.jsx'
import DeleteZone from '../components/DeleteZone.jsx'
import FilePicker from '../components/FilePicker.jsx'
import Options from '../components/Options.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const EMPTY = { fecha: '', tipo: 'dia', hora_desde: '', hora_hasta: '', motivo: '' }
const KINDS = [
  ['dia', 'Día completo', 'No vienes en todo el día'],
  ['horas', 'Unas horas', 'Sales un rato y vuelves'],
]

// Fecha local de hoy en YYYY-MM-DD, para no dejar elegir días pasados
function todayISO() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function PermissionForm() {
  const { id } = useParams()
  const isEdit = Boolean(id)
  const { user } = useAuth()
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [form, setForm] = useState(EMPTY)
  const [permission, setPermission] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(isEdit)
  const [saving, setSaving] = useState(false)
  const [file, setFile] = useState(null)
  const byHours = form.tipo === 'horas'

  useEffect(() => {
    if (!isEdit) return
    // No hay GET por id: la lista ya trae todo lo que el usuario puede ver
    api.get('/permisos')
      .then((res) => {
        const p = res.data.find((x) => String(x.id) === id)
        if (!p) return setError('No se encontró el permiso.')
        setPermission(p)
        setForm({
          fecha: p.fecha, tipo: p.hora_desde ? 'horas' : 'dia', motivo: p.motivo,
          hora_desde: formatTime(p.hora_desde), hora_hasta: formatTime(p.hora_hasta),
        })
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id, isEdit])

  const set = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  function finish(message) {
    if (drawer) drawer.close(message)
    else navigate('/permisos', { state: { message } })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!form.fecha) return setError('Elige la fecha del permiso.')
    if (byHours && (!form.hora_desde || !form.hora_hasta)) return setError('Indica desde y hasta qué hora.')
    if (byHours && form.hora_desde >= form.hora_hasta) return setError('La hora de fin debe ser después de la de inicio.')
    if (form.motivo.trim().length < 3) return setError('Cuéntanos el motivo del permiso.')
    if (!isEdit && !file) return setError('Adjunta el formato del permiso en PDF.')
    // Va como formulario con archivo: sin horas es el día completo
    const data = new FormData()
    data.append('fecha', form.fecha)
    if (byHours) {
      data.append('hora_desde', form.hora_desde)
      data.append('hora_hasta', form.hora_hasta)
    }
    data.append('motivo', form.motivo)
    if (file) data.append('archivo', file)
    setSaving(true)
    setError('')
    try {
      if (isEdit) await api.put(`/permisos/${id}`, data)
      else await api.post('/permisos', data)
      finish(isEdit ? 'Permiso actualizado. Los administradores ya saben del cambio.' : 'Permiso enviado. Te avisaremos cuando un administrador lo revise.')
    } catch (err) {
      setError(getErrorMessage(err))
      setSaving(false)
    }
  }

  async function remove() {
    setError('')
    try {
      await api.delete(`/permisos/${id}`)
      finish('Permiso eliminado.')
    } catch (err) {
      setError(getErrorMessage(err))
      throw err
    }
  }

  if (loading) return <Loading text="Cargando permiso…" />

  // Solo el dueño edita y solo mientras está pendiente; eliminar puede el dueño o un admin
  const isMine = !isEdit || permission?.user.id === user.id
  const editable = !isEdit || (isMine && permission?.estado === 'pendiente')
  const canDelete = isEdit && permission && (isMine || user.is_admin)
  const meta = !isEdit ? 'Lo revisa cualquier administrador'
    : !permission ? undefined
    : !isMine ? `De ${fullName(permission.user)} · ${permission.estado}`
    : editable ? 'Puedes cambiarlo mientras está pendiente' : `Ya fue ${permission.estado}: solo puedes eliminarlo`

  return (
    <>
      <FormHeader title={!isEdit ? 'Pedir permiso' : editable ? 'Editar permiso' : 'Permiso'} meta={meta} back="/permisos" backText="Volver a permisos" />
      <form className="panel form" onSubmit={handleSubmit} noValidate>
        {error && <ErrorMessage text={error} />}

        <fieldset className="form-grupo" disabled={!editable}>
          <Options name="tipo" legend="¿Cuánto tiempo?" value={form.tipo} opciones={KINDS}
            onChange={(kind) => setForm({ ...form, tipo: kind })} />

          <div className="field">
            <label htmlFor="fecha">Fecha</label>
            <input id="fecha" name="fecha" type="date" min={editable ? todayISO() : undefined} value={form.fecha} onChange={set} required />
          </div>

          {byHours && (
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

          {editable && (
            <FilePicker id="archivo" label={isEdit ? 'Cambiar el formato (PDF)' : 'Formato del permiso (PDF)'} required={!isEdit} file={file} onChange={setFile}
              hint={isEdit ? 'Déjalo vacío para mantener el PDF que ya subiste.' : 'Hasta 10 MB. Quien lo apruebe lo devuelve firmado.'} />
          )}
        </fieldset>

        {permission && (permission.documento_nombre || permission.firmado_nombre) && (
          <div className="permiso-pdfs">
            {permission.documento_nombre && (
              <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${id}/documento`, permission.documento_nombre).catch((err) => setError(getErrorMessage(err)))}>
                PDF de la solicitud
              </button>
            )}
            {permission.firmado_nombre && (
              <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${id}/firmado`, permission.firmado_nombre).catch((err) => setError(getErrorMessage(err)))}>
                PDF firmado
              </button>
            )}
          </div>
        )}

        {canDelete && <DeleteZone label="Eliminar permiso" question="¿Eliminar este permiso?" onDelete={remove} disabled={saving} />}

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

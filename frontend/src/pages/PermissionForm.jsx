import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import api, { PERMISSION_TYPES, downloadFile, formatTime, getErrorMessage, fullName } from '../api'
import { useAuth } from '../auth.jsx'
import { CancelButton, FormHeader, useDrawer } from '../components/Drawer.jsx'
import DeleteZone from '../components/DeleteZone.jsx'
import FilePicker from '../components/FilePicker.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

// Fecha local de hoy en YYYY-MM-DD, para no dejar elegir días pasados
function todayISO() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function emptyForm(user) {
  return {
    cedula: user.cedula || '',
    cargo: user.cargo || user.rol?.role_name || '',
    direccion: user.direccion || user.area?.nombre || '',
    fecha: '', fecha_fin: '', hora_desde: '', hora_hasta: '',
    tipo_permiso: 'citas_medicas', motivo: '', observaciones: '',
  }
}

function formFromPermission(p, user) {
  return {
    cedula: p.cedula || user.cedula || '',
    cargo: p.cargo || user.cargo || user.rol?.role_name || '',
    direccion: p.direccion || user.direccion || user.area?.nombre || '',
    fecha: p.fecha,
    fecha_fin: p.fecha_fin || p.fecha,
    hora_desde: formatTime(p.hora_desde),
    hora_hasta: formatTime(p.hora_hasta),
    tipo_permiso: p.tipo_permiso || 'citas_medicas',
    motivo: p.motivo || '',
    observaciones: p.observaciones || '',
  }
}

function validateForm(form) {
  const cedula = form.cedula.trim()
  if (!/^\d{6,20}$/.test(cedula)) return 'Escribe una cédula válida (solo números).'
  if (form.cargo.trim().length < 2) return 'Escribe el cargo.'
  if (form.direccion.trim().length < 2) return 'Escribe la dirección o unidad.'
  if (!form.fecha || !form.fecha_fin) return 'Elige la fecha de inicio y la fecha de fin.'
  if (form.fecha < todayISO()) return 'El permiso debe ser para un día posterior o para una hora que todavía no llega.'
  if (form.fecha_fin < form.fecha) return 'La fecha de fin no puede ser anterior a la fecha de inicio.'
  if (!form.hora_desde || !form.hora_hasta) return 'Indica la hora de inicio y la hora de fin.'
  if (form.hora_desde >= form.hora_hasta) return 'La hora de fin debe ser después de la de inicio.'
  if (form.motivo.trim().length < 3) return 'Cuéntanos la descripción del permiso.'
  return ''
}

export default function PermissionForm() {
  const { id } = useParams()
  const isEdit = Boolean(id)
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const drawer = useDrawer()
  const [form, setForm] = useState(() => emptyForm(user))
  const [permission, setPermission] = useState(null)
  const [signedFile, setSignedFile] = useState(null)
  const [error, setError] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(isEdit)
  const [saving, setSaving] = useState(false)
  const [uploading, setUploading] = useState(false)
  // Paso 1: datos del formato; paso 2: el PDF ya generado espera firma y envío
  const [step, setStep] = useState('form')
  // Al generar o regenerar el PDF se anima la pantalla de entrega
  const [generado, setGenerado] = useState(0)
  const [recienGenerado, setRecienGenerado] = useState(false)
  const uploadPanelRef = useRef(null)

  // Hora de inicio y fin de la jornada por defecto al pedir un permiso nuevo
  useEffect(() => {
    if (isEdit) return
    let ignore = false
    api.get('/horarios')
      .then((res) => {
        if (ignore) return
        const activo = res.data.find((h) => h.is_active)
        if (!activo) return
        setForm((current) => ({
          ...current,
          hora_desde: current.hora_desde || formatTime(activo.hora_ingreso),
          hora_hasta: current.hora_hasta || formatTime(activo.salida),
        }))
      })
      .catch(() => {})
    return () => { ignore = true }
  }, [isEdit])

  function scrollArriba(smooth = true) {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const behavior = smooth && !reduce ? 'smooth' : 'auto'
    const dialog = document.querySelector('dialog.drawer[open]')
    if (dialog) dialog.scrollTo({ top: 0, behavior })
    else window.scrollTo({ top: 0, behavior })
  }

  useEffect(() => {
    if (!recienGenerado) return
    // La nueva pantalla ya reemplazó al formulario: se muestra desde arriba
    const timer = setTimeout(() => scrollArriba(), 40)
    return () => clearTimeout(timer)
  }, [recienGenerado, generado, step])

  useEffect(() => {
    if (!isEdit) return
    // Si ya tenemos el permiso (recién creado o editado) no hace falta volver a consultar la lista
    if (permission && String(permission.id) === id) return
    let ignore = false
    // No hay GET por id: la lista ya trae todo lo que el usuario puede ver
    api.get('/permisos')
      .then((res) => {
        if (ignore) return
        const p = res.data.find((x) => String(x.id) === id)
        if (!p) {
          setPermission(null)
          setError('No se encontró el permiso.')
          return
        }
        setPermission(p)
        setForm(formFromPermission(p, user))
        // Un borrador pendiente de firma abre directo en el paso de firmar y enviar
        setStep(p.estado === 'pendiente' && !p.con_firma_solicitante ? 'upload' : 'form')
        setError('')
      })
      .catch((err) => { if (!ignore) setError(getErrorMessage(err)) })
      .finally(() => { if (!ignore) setLoading(false) })
    return () => { ignore = true }
  }, [id, isEdit, user, permission])

  function set(e) {
    setNotice('')
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  function setDate(e) {
    setNotice('')
    const { name, value } = e.target
    setForm((current) => ({
      ...current,
      [name]: value,
      ...(name === 'fecha' && (!current.fecha_fin || current.fecha_fin < value) ? { fecha_fin: value } : {}),
    }))
  }

  function finish(message) {
    if (drawer) drawer.close(message)
    else navigate('/permisos', { state: { message } })
  }

  function payload() {
    const data = new FormData()
    data.append('cedula', form.cedula.trim())
    data.append('cargo', form.cargo.trim())
    data.append('direccion', form.direccion.trim())
    data.append('fecha', form.fecha)
    data.append('fecha_fin', form.fecha_fin)
    data.append('hora_desde', form.hora_desde)
    data.append('hora_hasta', form.hora_hasta)
    data.append('tipo_permiso', form.tipo_permiso)
    data.append('motivo', form.motivo.trim())
    data.append('observaciones', form.observaciones.trim())
    return data
  }

  async function handleSave(e) {
    e.preventDefault()
    const validation = validateForm(form)
    if (validation) return setError(validation)
    setSaving(true)
    setError('')
    setNotice('')
    try {
      if (isEdit) {
        const res = await api.put(`/permisos/${id}`, payload())
        setPermission(res.data)
        setForm(formFromPermission(res.data, user))
        setSignedFile(null)
        setUploadError('')
        setNotice('Datos guardados. Se generó el PDF: descárgalo, fírmalo aparte y súbelo.')
      } else {
        const res = await api.post('/permisos', payload())
        setPermission(res.data)
        setForm(formFromPermission(res.data, user))
        setLoading(false)
        navigate(`/permisos/${res.data.id}/editar`, { replace: true, state: location.state })
      }
      setGenerado((n) => n + 1)
      setRecienGenerado(true)
      setStep('upload')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleUpload(e) {
    e.preventDefault()
    if (!signedFile) return setUploadError('Elige el PDF que firmaste aparte.')
    const data = new FormData()
    data.append('archivo', signedFile, signedFile.name || 'permiso_firmado.pdf')
    setUploading(true)
    setUploadError('')
    try {
      await api.put(`/permisos/${id}/documento-firmado`, data)
      finish('Permiso firmado enviado. Te avisaremos cuando lo revisen.')
    } catch (err) {
      setUploadError(getErrorMessage(err))
      setUploading(false)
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

  if (isEdit && !permission) {
    return (
      <>
        <FormHeader title="Permiso" back="/permisos" backText="Volver a permisos" />
        <ErrorMessage text={error || 'No se encontró el permiso.'} />
      </>
    )
  }

  // Solo el dueño edita y solo mientras está pendiente; eliminar puede el dueño o un admin
  const isMine = !isEdit || permission?.user.id === user.id
  const editable = !isEdit || (isMine && permission?.estado === 'pendiente')
  const canDelete = isEdit && permission && (isMine || user.is_admin)
  const draft = Boolean(permission && permission.estado === 'pendiente' && !permission.con_firma_solicitante)
  const sent = Boolean(permission && permission.estado === 'pendiente' && permission.con_firma_solicitante)
  const signedByRequester = permission?.con_firma_solicitante && (permission.documento_firmado_nombre || permission.documento_nombre)
  const owner = permission?.user || user
  // El dueño de un borrador ve la pantalla de firma/envío; puede volver a editar los datos
  const enPasoEntrega = Boolean(permission && editable && draft && isMine && step === 'upload')

  const title = enPasoEntrega ? 'Firmar y enviar permiso'
    : !isEdit ? 'Pedir permiso'
    : draft && isMine ? 'Editar permiso'
    : 'Permiso'
  const meta = enPasoEntrega ? 'Falta firmar y enviar el PDF'
    : !isEdit ? 'Completa el formato y genera el PDF para firmarlo aparte'
    : !isMine ? `De ${fullName(permission.user)} · ${permission.estado}`
    : draft ? 'Revisa los datos: si cambias algo se regenera el PDF'
    : sent ? 'Enviado: esperando aprobación'
    : `Ya fue ${permission.estado}: solo puedes eliminarlo`

  if (enPasoEntrega) {
    return (
      <>
        <FormHeader title={title} meta={meta} back="/permisos" backText="Volver a permisos" />
        <form key={`entrega-${generado}`} ref={uploadPanelRef} className="panel form permiso-entrega permiso-paso permiso-entrega-animada"
          onSubmit={handleUpload} noValidate>
          <ul className="permiso-progreso" aria-label="Estado del permiso">
            <li className="hecho">
              <span className="permiso-progreso-num" aria-hidden="true">✓</span>
              <div><strong>PDF generado</strong><p>Listo con los datos del permiso.</p></div>
            </li>
            <li className="actual">
              <span className="permiso-progreso-num" aria-hidden="true">2</span>
              <div><strong>Falta firmar</strong><p>Descárgalo y fírmalo con tu programa o dispositivo aparte.</p></div>
            </li>
            <li>
              <span className="permiso-progreso-num" aria-hidden="true">3</span>
              <div><strong>Falta enviar</strong><p>Sube el mismo PDF ya firmado para avisar a quien autoriza.</p></div>
            </li>
          </ul>

          <button type="button" className="btn btn-primary permiso-descargar"
            onClick={() => downloadFile(`/permisos/${id}/documento`, permission.documento_nombre).catch((err) => setUploadError(getErrorMessage(err)))}>
            Descargar PDF para firmar
          </button>

          {uploadError && <ErrorMessage text={uploadError} />}
          <FilePicker id="pdf-firmado-solicitante" label="PDF firmado por quien solicita"
            hint="Al enviarlo se notificará a quienes deben aprobarlo."
            file={signedFile} onChange={(file) => { setSignedFile(file); setUploadError('') }} />

          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={uploading || !signedFile} aria-busy={uploading}>
              {uploading && <span className="spinner" aria-hidden="true" />}
              {uploading ? 'Subiendo PDF…' : 'Subir PDF firmado y enviar'}
            </button>
            <button type="button" className="btn" onClick={() => { setStep('form'); scrollArriba(false) }}>
              Volver atrás para editar
            </button>
          </div>
        </form>
      </>
    )
  }

  return (
    <>
      <FormHeader title={title} meta={meta} back="/permisos" backText="Volver a permisos" />
      <form className={`panel form${permission && !(editable && draft) ? ' form-con-secuencia' : ''}`} onSubmit={handleSave} noValidate>
        {error && <ErrorMessage text={error} />}
        {notice && <div className="alert alert-success" role="status">{notice}</div>}

        <fieldset className="form-grupo" disabled={!editable}>
          <p className="hint form-nota">Completa el formato oficial. Al guardar se genera el PDF para que lo descargues, lo firmes aparte y lo subas.</p>

          <div className="field">
            <label htmlFor="nombre">Nombre</label>
            <input id="nombre" value={fullName(owner)} readOnly />
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="cedula">Cédula de identidad</label>
              <input id="cedula" name="cedula" value={form.cedula} onChange={set} inputMode="numeric" maxLength={20}
                autoComplete="off" required />
            </div>
            <div className="field">
              <label htmlFor="cargo">Cargo</label>
              <input id="cargo" name="cargo" value={form.cargo} onChange={set} maxLength={150}
                placeholder="Ej.: Analista de Laboratorio" required />
            </div>
          </div>

          <div className="field">
            <label htmlFor="direccion">Dirección / unidad</label>
            <input id="direccion" name="direccion" value={form.direccion} onChange={set} maxLength={200}
              placeholder="Ej.: Dirección de Acreditación en Laboratorios" required />
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="fecha">Fecha de inicio</label>
              <input id="fecha" name="fecha" type="date" min={todayISO()} value={form.fecha} onChange={setDate} required />
            </div>
            <div className="field">
              <label htmlFor="fecha_fin">Fecha de fin</label>
              <input id="fecha_fin" name="fecha_fin" type="date" min={form.fecha || todayISO()} value={form.fecha_fin}
                onChange={set} required />
            </div>
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="hora_desde">Hora de inicio</label>
              <input id="hora_desde" name="hora_desde" type="time" value={form.hora_desde} onChange={set} required />
            </div>
            <div className="field">
              <label htmlFor="hora_hasta">Hora de fin</label>
              <input id="hora_hasta" name="hora_hasta" type="time" value={form.hora_hasta} onChange={set} required />
            </div>
          </div>

          <fieldset className="tipo-permisos">
            <legend>Tipo de permiso</legend>
            <div className="tipo-grid">
              {PERMISSION_TYPES.map(([value, label]) => (
                <label key={value} className="tipo-opcion">
                  <input type="radio" name="tipo_permiso" value={value} checked={form.tipo_permiso === value}
                    onChange={set} />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="field">
            <label htmlFor="motivo">Descripción del permiso</label>
            <textarea id="motivo" name="motivo" rows={3} maxLength={300} value={form.motivo} onChange={set} required
              placeholder="Ej.: Asuntos personales" aria-describedby="motivo-ayuda" />
            <p id="motivo-ayuda" className="hint num">{form.motivo.length}/300</p>
          </div>

          <div className="field">
            <label htmlFor="observaciones">Observaciones <span className="optional">(opcional · uso de DATH y DE)</span></label>
            <textarea id="observaciones" name="observaciones" rows={2} maxLength={500} value={form.observaciones}
              onChange={set} aria-describedby="observaciones-ayuda" />
            <p id="observaciones-ayuda" className="hint num">{form.observaciones.length}/500</p>
          </div>

          {editable && sent && (
            <p className="hint form-nota">Si cambias los datos, se generará otro PDF y tendrás que volver a firmarlo y subirlo.</p>
          )}
        </fieldset>

        {canDelete && <DeleteZone label="Eliminar permiso" question="¿Eliminar este permiso?" onDelete={remove} disabled={saving || uploading} />}

        <div className="form-actions">
          {editable && (
            <button type="submit" className="btn btn-primary" disabled={saving || uploading} aria-busy={saving}>
              {saving && <span className="spinner" aria-hidden="true" />}
              {saving ? 'Generando PDF…' : isEdit ? 'Guardar cambios y regenerar PDF' : 'Generar PDF'}
            </button>
          )}
          <CancelButton to="/permisos" />
        </div>
      </form>

      {permission && !(editable && draft) && (
        <section className="panel form permiso-entrega">
          <h3>PDF del permiso</h3>
          {signedByRequester && (
            <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${id}/documento-firmado`, signedByRequester).catch((err) => setError(getErrorMessage(err)))}>
              Ver PDF firmado por solicitante
            </button>
          )}
          {!permission.con_firma_solicitante && permission.documento_nombre && (
            <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${id}/documento`, permission.documento_nombre).catch((err) => setError(getErrorMessage(err)))}>
              Ver PDF de la solicitud
            </button>
          )}
          {permission.firmado_nombre && (
            <button type="button" className="btn btn-small" onClick={() => downloadFile(`/permisos/${id}/firmado`, permission.firmado_nombre).catch((err) => setError(getErrorMessage(err)))}>
              Ver PDF final firmado
            </button>
          )}
          {sent && (
            <p className="hint">Ya enviaste el PDF firmado. Quien autoriza lo descargará, lo firmará con su programa aparte y lo subirá para aprobar.</p>
          )}
        </section>
      )}
    </>
  )
}

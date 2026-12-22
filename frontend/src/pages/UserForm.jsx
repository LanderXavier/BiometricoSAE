import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { getErrorMessage } from '../api'
import { useAuth } from '../auth.jsx'
import { CancelButton, FormHeader, useDrawer } from '../components/Drawer.jsx'
import DeleteZone from '../components/DeleteZone.jsx'
import Options from '../components/Options.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const emptyForm = {
  nombres: '', apellidos: '', fecha_nac: '', email: '', contacto: '',
  cedula: '', cargo: '', direccion: '',
  username: '', password: '', id_area: '', id_rol: '', is_admin: false, is_active: true,
}

function validate(form, isEdit) {
  const errors = {}
  if (form.nombres.trim().length < 2) errors.nombres = 'Escribe los nombres.'
  if (form.apellidos.trim().length < 2) errors.apellidos = 'Escribe los apellidos.'
  if (!/^\S+@\S+\.\S+$/.test(form.email)) errors.email = 'Escribe un correo válido.'
  if (!/^[0-9+ ]*$/.test(form.contacto)) errors.contacto = 'Solo números, espacios y el signo +.'
  if (form.cedula.trim() && !/^[0-9]{6,20}$/.test(form.cedula.trim())) errors.cedula = 'Solo números, entre 6 y 20 dígitos.'
  // Al editar, la contraseña vacía significa "no cambiarla"
  if ((!isEdit || form.password) && form.password.length < 8) errors.password = 'Al menos 8 caracteres.'
  if (!form.id_area) errors.id_area = 'Elige el área.'
  if (!form.id_rol) errors.id_rol = 'Elige el rol.'
  return errors
}

// Vista previa del usuario de ingreso; el servidor lo arma igual (y lo numera si ya existe otra persona igual)
const firstWord = (text) => (text.trim().split(/\s+/)[0] || '').normalize('NFKD').toLowerCase().replace(/[^a-z0-9]/g, '')
function previewUsername(form) {
  const first = firstWord(form.nombres), last = firstWord(form.apellidos)
  return first && last ? `${first}.${last}` : ''
}

function Field({ name, label, error, children }) {
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      {children}
      {error && <p id={`${name}-error`} className="field-error">{error}</p>}
    </div>
  )
}

export default function UserForm() {
  const { id } = useParams()
  const isEdit = Boolean(id)
  const { user: me } = useAuth()
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [form, setForm] = useState(emptyForm)
  const [areas, setAreas] = useState([])
  const [roles, setRoles] = useState([])
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    Promise.all([
      api.get('/areas'),
      api.get('/roles'),
      isEdit ? api.get(`/users/${id}`) : Promise.resolve(null),
    ])
      .then(([a, r, u]) => {
        setAreas(a.data)
        setRoles(r.data)
        if (u) setForm({ ...emptyForm, ...u.data, fecha_nac: u.data.fecha_nac || '', id_area: u.data.id_area || '', id_rol: u.data.id_rol || '', password: '' })
      })
      .catch((err) => setServerError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id, isEdit])

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  // Props comunes de cada campo: valor, cambio y error accesible
  const bind = (name) => ({
    id: name, name, value: form[name], onChange: handleChange,
    'aria-invalid': Boolean(errors[name]), 'aria-describedby': errors[name] ? `${name}-error` : undefined,
  })

  async function handleSubmit(e) {
    e.preventDefault()
    const newErrors = validate(form, isEdit)
    setErrors(newErrors)
    if (Object.keys(newErrors).length > 0) return

    const data = {
      nombres: form.nombres.trim(), apellidos: form.apellidos.trim(), email: form.email.trim(),
      contacto: form.contacto.trim(), fecha_nac: form.fecha_nac || null,
      cedula: form.cedula.trim(), cargo: form.cargo.trim(), direccion: form.direccion.trim(),
      id_area: Number(form.id_area), id_rol: Number(form.id_rol), is_admin: form.is_admin,
    }
    if (form.password) data.password = form.password

    setSaving(true)
    setServerError('')
    try {
      if (isEdit) await api.put(`/users/${id}`, { ...data, is_active: form.is_active })
      else await api.post('/users', data)
      const message = isEdit ? 'Empleado actualizado.' : 'Empleado registrado.'
      if (drawer) drawer.close(message)
      else navigate('/empleados', { state: { message } })
    } catch (err) {
      setServerError(getErrorMessage(err))
      setSaving(false)
    }
  }

  async function remove() {
    setServerError('')
    try {
      await api.delete(`/users/${id}`)
      if (drawer) drawer.close('Empleado eliminado.')
      else navigate('/empleados', { state: { message: 'Empleado eliminado.' } })
    } catch (err) {
      setServerError(getErrorMessage(err))
      throw err
    }
  }

  if (loading) return <Loading text="Cargando…" />

  // Al editar se muestra también el área o rol actual aunque esté inactivo, para no perderlo en el select
  const options = (list, current) => list.filter((x) => x.is_active || x.id === Number(current))
  const isMe = isEdit && me.id === Number(id)

  return (
    <>
      <FormHeader title={isEdit ? 'Editar empleado' : 'Registrar empleado'} meta={isEdit ? form.username : 'Podrá ingresar con su usuario y contraseña'} back="/empleados" backText="Volver a empleados" />

      <form className="panel form" onSubmit={handleSubmit} noValidate>
        {serverError && <ErrorMessage text={serverError} />}

        <div className="field-row">
          <Field name="nombres" label="Nombres" error={errors.nombres}><input {...bind('nombres')} autoComplete="off" /></Field>
          <Field name="apellidos" label="Apellidos" error={errors.apellidos}><input {...bind('apellidos')} autoComplete="off" /></Field>
        </div>
        <div className="field-row">
          <Field name="fecha_nac" label={<>Fecha de nacimiento <span className="optional">(opcional)</span></>}>
            <input {...bind('fecha_nac')} type="date" />
          </Field>
          <Field name="contacto" label={<>Teléfono de contacto <span className="optional">(opcional)</span></>} error={errors.contacto}>
            <input {...bind('contacto')} type="tel" inputMode="tel" />
          </Field>
        </div>
        <Field name="email" label="Correo" error={errors.email}><input {...bind('email')} type="email" /></Field>

        <div className="field-row">
          <Field name="cedula" label={<>Cédula <span className="optional">(para permisos)</span></>} error={errors.cedula}>
            <input {...bind('cedula')} inputMode="numeric" maxLength={20} autoComplete="off" />
          </Field>
          <Field name="cargo" label={<>Cargo <span className="optional">(para permisos)</span></>}>
            <input {...bind('cargo')} maxLength={150} placeholder="Ej.: Analista de Laboratorio" autoComplete="off" />
          </Field>
        </div>
        <Field name="direccion" label={<>Dirección o unidad <span className="optional">(para permisos)</span></>}>
          <input {...bind('direccion')} maxLength={200} placeholder="Ej.: Dirección de Acreditación en Laboratorios" autoComplete="off" />
        </Field>

        <div className="field-row">
          <Field name="id_area" label="Área" error={errors.id_area}>
            <select {...bind('id_area')}>
              <option value="">Elige un área</option>
              {options(areas, form.id_area).map((a) => <option key={a.id} value={a.id}>{a.iniciales} · {a.nombre}</option>)}
            </select>
          </Field>
          <Field name="id_rol" label="Rol" error={errors.id_rol}>
            <select {...bind('id_rol')}>
              <option value="">Elige un rol</option>
              {options(roles, form.id_rol).map((r) => <option key={r.id} value={r.id}>{r.role_name}</option>)}
            </select>
          </Field>
        </div>

        <div className="field-row">
          <div className="field">
            <label htmlFor="username">Usuario de ingreso</label>
            <input id="username" value={previewUsername(form) || form.username} readOnly aria-describedby="username-ayuda"
              placeholder="Se arma con el nombre" />
            <p id="username-ayuda" className="hint">Primer nombre.primer apellido. No cambia aunque cambie de área.</p>
          </div>
          <Field name="password" label={isEdit ? 'Nueva contraseña (vacía = no cambiar)' : 'Contraseña'} error={errors.password}>
            <input {...bind('password')} type="password" autoComplete="new-password" />
          </Field>
        </div>

        <Options name="is_admin" legend="¿Administra el sistema?" value={form.is_admin} disabled={isMe}
          onChange={(v) => setForm({ ...form, is_admin: v })} opciones={[
            [false, 'No', 'Timbra y pide permisos'],
            [true, 'Sí', 'Además gestiona empleados y horarios, y aprueba permisos de todas las áreas'],
          ]} />
        {isEdit && (
          <Options name="is_active" legend="Estado" value={form.is_active} disabled={isMe}
            onChange={(v) => setForm({ ...form, is_active: v })} opciones={[
              [true, 'Activo', 'Puede ingresar al sistema'],
              [false, 'Inactivo', 'No puede ingresar; sus registros se conservan'],
            ]} />
        )}
        {isMe && <p className="hint">No puedes quitarte el rol de administrador ni desactivarte a ti mismo.</p>}

        {isEdit && !isMe && (
          <DeleteZone label="Eliminar empleado" question="¿Eliminar este empleado? Solo se puede si no tiene marcaciones; si las tiene, desactívalo." onDelete={remove} disabled={saving} />
        )}
        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? 'Guardando…' : isEdit ? 'Guardar cambios' : 'Registrar empleado'}
          </button>
          <CancelButton to="/empleados" />
        </div>
      </form>
    </>
  )
}

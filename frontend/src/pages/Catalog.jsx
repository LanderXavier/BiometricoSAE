// Áreas y roles comparten pantalla: solo cambian el endpoint, los textos y los campos
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import api, { getErrorMessage, fullName } from '../api'
import { CancelButton, FormHeader, useDrawer, useDrawerLink } from '../components/Drawer.jsx'
import DeleteZone from '../components/DeleteZone.jsx'
import Options from '../components/Options.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const CONFIG = {
  areas: {
    titulo: 'Áreas',
    singular: 'área',
    nueva: '/areas/nueva',
    buttonLabel: 'Registrar área',
    createdMsg: 'Área registrada.',
    inactivo: 'No se asigna a nuevos empleados',
    meta: 'Dirección a la que pertenece cada empleado',
    // El jefe del área aprueba los permisos de su gente, junto con los administradores
    withManager: true,
    fields: [
      { name: 'iniciales', label: 'Iniciales', hint: 'Ej.: DAI, DAL. Solo letras.', rule: (v) => /^[A-Za-z]{2,10}$/.test(v) || 'Entre 2 y 10 letras, sin espacios.' },
      { name: 'nombre', label: 'Nombre del área', rule: (v) => v.trim().length >= 3 || 'Escribe al menos 3 caracteres.' },
    ],
  },
  roles: {
    titulo: 'Roles',
    singular: 'rol',
    nueva: '/roles/nuevo',
    buttonLabel: 'Registrar rol',
    createdMsg: 'Rol registrado.',
    inactivo: 'No se asigna a nuevos empleados',
    meta: 'Cargo del empleado',
    // Solo los cargos de jefatura (nivel medio) pueden quedar como responsables de un área
    withLevel: true,
    fields: [
      { name: 'role_name', label: 'Nombre del rol', hint: 'Cargo del empleado, p. ej. Director de área.', rule: (v) => v.trim().length >= 3 || 'Escribe al menos 3 caracteres.' },
    ],
  },
}

// Jerarquía del SAE, de arriba hacia abajo
const LEVELS = [
  ['ejecutivo', 'Ejecutivo', 'Director Ejecutivo: aprueba los permisos de todas las áreas'],
  ['jefatura', 'Jefatura', 'Director o responsable de unidad: puede estar a cargo de un área'],
  ['operativo', 'Operativo', 'Técnico, gestor u otro cargo sin gente a cargo'],
]

function StatusTag({ activo: active }) {
  return <span className={`tag ${active ? 'tag-activo' : 'tag-inactivo'}`}>{active ? 'Activo' : 'Inactivo'}</span>
}

export function CatalogList({ tipo: kind }) {
  const cfg = CONFIG[kind]
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  function load() {
    setLoading(true)
    setError('')
    api.get(`/${kind}`)
      .then((res) => setItems(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [kind])

  return (
    <>
      <div className="page-header">
        <h1>{cfg.titulo}</h1>
        <Link to={cfg.nueva} state={drawerLink} className="btn btn-primary">{cfg.buttonLabel}</Link>
      </div>

      {location.state?.message && <div className="alert alert-success" role="status">{location.state.message}</div>}

      {loading && <Loading text={`Cargando ${cfg.titulo.toLowerCase()}…`} />}
      {!loading && error && <ErrorMessage text={error} onRetry={load} />}
      {!loading && !error && items.length === 0 && (
        <Empty><p>Aún no hay {cfg.titulo.toLowerCase()}. Registra la primera para poder asignarla a los empleados.</p></Empty>
      )}
      {!loading && !error && items.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              {cfg.fields.map((c) => <th key={c.name} scope="col">{c.label}</th>)}
              {cfg.withManager && <th scope="col">Responsable</th>}
              {cfg.withLevel && <th scope="col">Nivel</th>}
              <th scope="col">Estado</th>
              <th scope="col"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                {cfg.fields.map((c, i) => (
                  <td key={c.name} data-label={c.label} className={i === 0 ? 'row-title cell-head' : undefined}>{item[c.name]}</td>
                ))}
                {cfg.withManager && (
                  <td data-label="Responsable">{item.responsable ? fullName(item.responsable) : <span className="muted">Sin responsable</span>}</td>
                )}
                {cfg.withLevel && <td data-label="Nivel">{LEVELS.find(([v]) => v === item.nivel)?.[1]}</td>}
                <td data-label="Estado"><StatusTag activo={item.is_active} /></td>
                <td className="actions">
                  <Link to={`/${kind}/${item.id}/editar`} state={drawerLink} className="btn btn-small">
                    Editar<span className="sr-only"> {item[cfg.fields[0].name]}</span>
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

export function CatalogForm({ tipo: kind }) {
  const cfg = CONFIG[kind]
  const { id } = useParams()
  const isEdit = Boolean(id)
  const navigate = useNavigate()
  const drawer = useDrawer()
  const empty = Object.fromEntries([...cfg.fields.map((c) => [c.name, '']), ['is_active', true], ['nivel', 'operativo']])
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(isEdit)
  const [saving, setSaving] = useState(false)
  const [employees, setEmployees] = useState([])

  useEffect(() => {
    if (!cfg.withManager) return
    api.get('/users').then((res) => setEmployees(res.data.filter((u) => u.is_active && u.rol?.nivel === 'jefatura'))).catch(() => {})
  }, [cfg.withManager])

  useEffect(() => {
    if (!isEdit) return
    // No hay GET por id: la lista es corta y ya trae todo
    api.get(`/${kind}`)
      .then((res) => {
        const item = res.data.find((x) => String(x.id) === id)
        if (item) setForm({ ...item, responsable_id: item.responsable_id ?? '' })
        else setServerError('No se encontró el registro.')
      })
      .catch((err) => setServerError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id, isEdit, kind])

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    const newErrors = {}
    cfg.fields.forEach((c) => {
      const r = c.rule(form[c.name])
      if (r !== true) newErrors[c.name] = r
    })
    setErrors(newErrors)
    if (Object.keys(newErrors).length > 0) return

    const data = { is_active: form.is_active }
    if (cfg.withManager) data.responsable_id = form.responsable_id ? Number(form.responsable_id) : null
    if (cfg.withLevel) data.nivel = form.nivel
    cfg.fields.forEach((c) => { data[c.name] = form[c.name].trim() })
    if (data.iniciales) data.iniciales = data.iniciales.toUpperCase()

    setSaving(true)
    setServerError('')
    try {
      if (isEdit) await api.put(`/${kind}/${id}`, data)
      else await api.post(`/${kind}`, data)
      const message = isEdit ? 'Cambios guardados.' : cfg.createdMsg
      if (drawer) drawer.close(message)
      else navigate(`/${kind}`, { state: { message } })
    } catch (err) {
      setServerError(getErrorMessage(err))
      setSaving(false)
    }
  }

  async function remove() {
    setServerError('')
    try {
      await api.delete(`/${kind}/${id}`)
      const message = cfg.singular === 'área' ? 'Área eliminada.' : 'Rol eliminado.'
      if (drawer) drawer.close(message)
      else navigate(`/${kind}`, { state: { message } })
    } catch (err) {
      setServerError(getErrorMessage(err))
      throw err
    }
  }

  if (loading) return <Loading />

  return (
    <>
      <FormHeader title={isEdit ? `Editar ${cfg.singular}` : cfg.buttonLabel} meta={cfg.meta} back={`/${kind}`} backText={`Volver a ${cfg.titulo.toLowerCase()}`} />
      <form className="panel form" onSubmit={handleSubmit} noValidate>
        {serverError && <ErrorMessage text={serverError} />}
        {cfg.fields.map((c) => (
          <div className="field" key={c.name}>
            <label htmlFor={c.name}>{c.label}</label>
            <input
              id={c.name} name={c.name} value={form[c.name]} onChange={handleChange}
              aria-invalid={Boolean(errors[c.name])} aria-describedby={`${c.name}-ayuda`}
            />
            {errors[c.name]
              ? <p id={`${c.name}-ayuda`} className="field-error">{errors[c.name]}</p>
              : c.hint && <p id={`${c.name}-ayuda`} className="hint">{c.hint}</p>}
          </div>
        ))}
        {cfg.withManager && (
          <div className="field">
            <label htmlFor="responsable_id">Responsable del área <span className="optional">(opcional)</span></label>
            <select id="responsable_id" name="responsable_id" value={form.responsable_id ?? ''} onChange={handleChange} aria-describedby="responsable-ayuda">
              <option value="">Sin responsable</option>
              {employees.map((u) => (
                <option key={u.id} value={u.id}>{fullName(u)}{u.rol ? ` · ${u.rol.role_name}` : ''}</option>
              ))}
            </select>
            <p id="responsable-ayuda" className="hint">
              {employees.length === 0 && !form.responsable_id
                ? 'Nadie tiene todavía un cargo de jefatura. Asigna a un empleado el rol Director de área o Responsable de unidad.'
                : 'Solo aparecen los empleados con cargo de jefatura. Aprueba los permisos de su gente, junto con los administradores.'}
            </p>
          </div>
        )}
        {cfg.withLevel && (
          <Options name="nivel" legend="Nivel en la jerarquía" value={form.nivel}
            onChange={(v) => setForm({ ...form, nivel: v })} opciones={LEVELS} />
        )}
        <Options name="is_active" legend="Estado" value={form.is_active}
          onChange={(v) => setForm({ ...form, is_active: v })} opciones={[
            [true, 'Activo', 'Se puede asignar a empleados'],
            [false, 'Inactivo', cfg.inactivo],
          ]} />
        {isEdit && (
          <DeleteZone label={`Eliminar ${cfg.singular}`} question={`¿Eliminar ${cfg.singular === 'área' ? 'esta área' : 'este rol'}?`} onDelete={remove} disabled={saving} />
        )}
        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Guardando…' : 'Guardar'}</button>
          <CancelButton to={`/${kind}`} />
        </div>
      </form>
    </>
  )
}

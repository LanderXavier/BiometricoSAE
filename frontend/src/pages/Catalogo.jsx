// Áreas y roles comparten pantalla: solo cambian el endpoint, los textos y los campos
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import api, { getErrorMessage, nombreCompleto } from '../api'
import { CancelButton, FormHeader, useDrawer, useDrawerLink } from '../components/Drawer.jsx'
import Opciones from '../components/Opciones.jsx'
import { Empty, ErrorMessage, Loading } from '../components/Status.jsx'

const CONFIG = {
  areas: {
    titulo: 'Áreas',
    singular: 'área',
    nueva: '/areas/nueva',
    boton: 'Registrar área',
    creado: 'Área registrada.',
    inactivo: 'No se asigna a nuevos empleados',
    meta: 'Dirección a la que pertenece cada empleado',
    // El jefe del área aprueba los permisos de su gente, junto con los administradores
    conResponsable: true,
    campos: [
      { name: 'iniciales', label: 'Iniciales', hint: 'Ej.: DAI, DAL. Solo letras.', valida: (v) => /^[A-Za-z]{2,10}$/.test(v) || 'Entre 2 y 10 letras, sin espacios.' },
      { name: 'nombre', label: 'Nombre del área', valida: (v) => v.trim().length >= 3 || 'Escribe al menos 3 caracteres.' },
    ],
  },
  roles: {
    titulo: 'Roles',
    singular: 'rol',
    nueva: '/roles/nuevo',
    boton: 'Registrar rol',
    creado: 'Rol registrado.',
    inactivo: 'No se asigna a nuevos empleados',
    meta: 'Cargo del empleado',
    // Solo los cargos de jefatura (nivel medio) pueden quedar como responsables de un área
    conJefatura: true,
    campos: [
      { name: 'role_name', label: 'Nombre del rol', hint: 'Cargo del empleado, p. ej. Director de área.', valida: (v) => v.trim().length >= 3 || 'Escribe al menos 3 caracteres.' },
    ],
  },
}

// Jerarquía del SAE, de arriba hacia abajo
const NIVELES = [
  ['ejecutivo', 'Ejecutivo', 'Director Ejecutivo: aprueba los permisos de todas las áreas'],
  ['jefatura', 'Jefatura', 'Director o responsable de unidad: puede estar a cargo de un área'],
  ['operativo', 'Operativo', 'Técnico, gestor u otro cargo sin gente a cargo'],
]

function EstadoTag({ activo }) {
  return <span className={`tag ${activo ? 'tag-activo' : 'tag-inactivo'}`}>{activo ? 'Activo' : 'Inactivo'}</span>
}

export function CatalogoList({ tipo }) {
  const cfg = CONFIG[tipo]
  const location = useLocation()
  const drawerLink = useDrawerLink()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  function load() {
    setLoading(true)
    setError('')
    api.get(`/${tipo}`)
      .then((res) => setItems(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(load, [tipo])

  return (
    <>
      <div className="page-header">
        <h1>{cfg.titulo}</h1>
        <Link to={cfg.nueva} state={drawerLink} className="btn btn-primary">{cfg.boton}</Link>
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
              {cfg.campos.map((c) => <th key={c.name} scope="col">{c.label}</th>)}
              {cfg.conResponsable && <th scope="col">Responsable</th>}
              {cfg.conJefatura && <th scope="col">Nivel</th>}
              <th scope="col">Estado</th>
              <th scope="col"><span className="sr-only">Acciones</span></th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                {cfg.campos.map((c, i) => (
                  <td key={c.name} data-label={c.label} className={i === 0 ? 'row-title cell-head' : undefined}>{item[c.name]}</td>
                ))}
                {cfg.conResponsable && (
                  <td data-label="Responsable">{item.responsable ? nombreCompleto(item.responsable) : <span className="muted">Sin responsable</span>}</td>
                )}
                {cfg.conJefatura && <td data-label="Nivel">{NIVELES.find(([v]) => v === item.nivel)?.[1]}</td>}
                <td data-label="Estado"><EstadoTag activo={item.is_active} /></td>
                <td className="actions">
                  <Link to={`/${tipo}/${item.id}/editar`} state={drawerLink} className="btn btn-small">
                    Editar<span className="sr-only"> {item[cfg.campos[0].name]}</span>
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

export function CatalogoForm({ tipo }) {
  const cfg = CONFIG[tipo]
  const { id } = useParams()
  const isEdit = Boolean(id)
  const navigate = useNavigate()
  const drawer = useDrawer()
  const vacio = Object.fromEntries([...cfg.campos.map((c) => [c.name, '']), ['is_active', true], ['nivel', 'operativo']])
  const [form, setForm] = useState(vacio)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(isEdit)
  const [saving, setSaving] = useState(false)
  const [empleados, setEmpleados] = useState([])

  useEffect(() => {
    if (!cfg.conResponsable) return
    api.get('/users').then((res) => setEmpleados(res.data.filter((u) => u.is_active && u.rol?.nivel === 'jefatura'))).catch(() => {})
  }, [cfg.conResponsable])

  useEffect(() => {
    if (!isEdit) return
    // No hay GET por id: la lista es corta y ya trae todo
    api.get(`/${tipo}`)
      .then((res) => {
        const item = res.data.find((x) => String(x.id) === id)
        if (item) setForm({ ...item, responsable_id: item.responsable_id ?? '' })
        else setServerError('No se encontró el registro.')
      })
      .catch((err) => setServerError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id, isEdit, tipo])

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    const newErrors = {}
    cfg.campos.forEach((c) => {
      const r = c.valida(form[c.name])
      if (r !== true) newErrors[c.name] = r
    })
    setErrors(newErrors)
    if (Object.keys(newErrors).length > 0) return

    const data = { is_active: form.is_active }
    if (cfg.conResponsable) data.responsable_id = form.responsable_id ? Number(form.responsable_id) : null
    if (cfg.conJefatura) data.nivel = form.nivel
    cfg.campos.forEach((c) => { data[c.name] = form[c.name].trim() })
    if (data.iniciales) data.iniciales = data.iniciales.toUpperCase()

    setSaving(true)
    setServerError('')
    try {
      if (isEdit) await api.put(`/${tipo}/${id}`, data)
      else await api.post(`/${tipo}`, data)
      const message = isEdit ? 'Cambios guardados.' : cfg.creado
      if (drawer) drawer.close(message)
      else navigate(`/${tipo}`, { state: { message } })
    } catch (err) {
      setServerError(getErrorMessage(err))
      setSaving(false)
    }
  }

  if (loading) return <Loading />

  return (
    <>
      <FormHeader title={isEdit ? `Editar ${cfg.singular}` : cfg.boton} meta={cfg.meta} back={`/${tipo}`} backText={`Volver a ${cfg.titulo.toLowerCase()}`} />
      <form className="panel form" onSubmit={handleSubmit} noValidate>
        {serverError && <ErrorMessage text={serverError} />}
        {cfg.campos.map((c) => (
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
        {cfg.conResponsable && (
          <div className="field">
            <label htmlFor="responsable_id">Responsable del área <span className="optional">(opcional)</span></label>
            <select id="responsable_id" name="responsable_id" value={form.responsable_id ?? ''} onChange={handleChange} aria-describedby="responsable-ayuda">
              <option value="">Sin responsable</option>
              {empleados.map((u) => (
                <option key={u.id} value={u.id}>{nombreCompleto(u)}{u.rol ? ` · ${u.rol.role_name}` : ''}</option>
              ))}
            </select>
            <p id="responsable-ayuda" className="hint">
              {empleados.length === 0 && !form.responsable_id
                ? 'Nadie tiene todavía un cargo de jefatura. Asigna a un empleado el rol Director de área o Responsable de unidad.'
                : 'Solo aparecen los empleados con cargo de jefatura. Aprueba los permisos de su gente, junto con los administradores.'}
            </p>
          </div>
        )}
        {cfg.conJefatura && (
          <Opciones name="nivel" legend="Nivel en la jerarquía" value={form.nivel}
            onChange={(v) => setForm({ ...form, nivel: v })} opciones={NIVELES} />
        )}
        <Opciones name="is_active" legend="Estado" value={form.is_active}
          onChange={(v) => setForm({ ...form, is_active: v })} opciones={[
            [true, 'Activo', 'Se puede asignar a empleados'],
            [false, 'Inactivo', cfg.inactivo],
          ]} />
        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Guardando…' : 'Guardar'}</button>
          <CancelButton to={`/${tipo}`} />
        </div>
      </form>
    </>
  )
}

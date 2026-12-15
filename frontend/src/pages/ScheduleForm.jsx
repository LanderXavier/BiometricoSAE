import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { formatTime, getErrorMessage } from '../api'
import { CancelButton, FormHeader, useDrawer } from '../components/Drawer.jsx'
import DeleteZone from '../components/DeleteZone.jsx'
import Options from '../components/Options.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

const FIELDS = [
  ['hora_ingreso', 'Hora de ingreso', 'Pasada esta hora más la tolerancia, el ingreso queda como atraso.'],
  ['almuerzo', 'Inicio de almuerzo', 'Desde esta hora se puede marcar la salida a almorzar.'],
  ['regreso_almuerzo', 'Fin de almuerzo', 'El regreso debe marcarse antes de esta hora.'],
  ['salida', 'Hora de salida', 'No se puede marcar la salida antes de esta hora.'],
]

const empty = { hora_ingreso: '08:00', almuerzo: '13:00', regreso_almuerzo: '14:00', salida: '17:00', minutos_almuerzo: 30, minutos_tolerancia: 5, minutos_cierre: 5, is_active: true }

export default function ScheduleForm() {
  const { id } = useParams()
  const isEdit = Boolean(id)
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [form, setForm] = useState(empty)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(isEdit)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!isEdit) return
    api.get('/horarios')
      .then((res) => {
        const h = res.data.find((x) => String(x.id) === id)
        if (!h) return setError('No se encontró el horario.')
        // <input type="time"> espera HH:MM
        setForm({ ...h, ...Object.fromEntries(FIELDS.map(([k]) => [k, formatTime(h[k])])) })
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id, isEdit])

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    const horas = FIELDS.map(([k]) => form[k])
    if (horas.some((h) => !h)) return setError('Completa las cuatro horas.')
    // "HH:MM" se compara bien como texto
    if (!horas.every((h, i) => i === 0 || horas[i - 1] < h)) {
      return setError('Las horas deben ir en orden: ingreso, almuerzo, fin de almuerzo y salida.')
    }
    const minutes = Number(form.minutos_almuerzo)
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 240) return setError('El tiempo de almuerzo debe estar entre 1 y 240 minutos.')
    const tolerance = Number(form.minutos_tolerancia)
    if (!Number.isInteger(tolerance) || tolerance < 0 || tolerance > 120) return setError('La tolerancia de ingreso debe estar entre 0 y 120 minutos.')
    const closing = Number(form.minutos_cierre)
    if (!Number.isInteger(closing) || closing < 0 || closing > 240) return setError('El cierre automático debe estar entre 0 y 240 minutos.')

    const data = {
      ...Object.fromEntries(FIELDS.map(([k]) => [k, form[k]])),
      minutos_almuerzo: minutes, minutos_tolerancia: tolerance, minutos_cierre: closing, is_active: form.is_active,
    }
    setSaving(true)
    setError('')
    try {
      if (isEdit) await api.put(`/horarios/${id}`, data)
      else await api.post('/horarios', data)
      const message = isEdit ? 'Horario actualizado.' : 'Horario registrado.'
      if (drawer) drawer.close(message)
      else navigate('/horarios', { state: { message } })
    } catch (err) {
      setError(getErrorMessage(err))
      setSaving(false)
    }
  }

  async function remove() {
    setError('')
    try {
      await api.delete(`/horarios/${id}`)
      if (drawer) drawer.close('Horario eliminado.')
      else navigate('/horarios', { state: { message: 'Horario eliminado.' } })
    } catch (err) {
      setError(getErrorMessage(err))
      throw err
    }
  }

  if (loading) return <Loading />

  return (
    <>
      <FormHeader title={isEdit ? 'Editar horario' : 'Registrar horario'} meta="Las marcaciones se validan contra el horario activo" back="/horarios" backText="Volver a horarios" />
      <form className="panel form" onSubmit={handleSubmit} noValidate>
        {error && <ErrorMessage text={error} />}
        <div className="field-row">
          {FIELDS.map(([name, label, hint]) => (
            <div className="field" key={name}>
              <label htmlFor={name}>{label}</label>
              <input id={name} name={name} type="time" value={form[name]} onChange={handleChange} aria-describedby={`${name}-ayuda`} />
              <p id={`${name}-ayuda`} className="hint">{hint}</p>
            </div>
          ))}
        </div>
        <div className="field">
          <label htmlFor="minutos_almuerzo">Tiempo máximo de almuerzo (minutos)</label>
          <input id="minutos_almuerzo" name="minutos_almuerzo" type="number" min="1" max="240" inputMode="numeric" value={form.minutos_almuerzo} onChange={handleChange} />
        </div>
        <div className="field-row">
          <div className="field">
            <label htmlFor="minutos_tolerancia">Tolerancia de ingreso (minutos)</label>
            <input id="minutos_tolerancia" name="minutos_tolerancia" type="number" min="0" max="120" inputMode="numeric"
              value={form.minutos_tolerancia} onChange={handleChange} aria-describedby="minutos_tolerancia-ayuda" />
            <p id="minutos_tolerancia-ayuda" className="hint">Con 5, quien entra a las 08:00 puede timbrar hasta las 08:05 sin atraso.</p>
          </div>
          <div className="field">
            <label htmlFor="minutos_cierre">Salida automática (minutos después de la salida)</label>
            <input id="minutos_cierre" name="minutos_cierre" type="number" min="0" max="240" inputMode="numeric"
              value={form.minutos_cierre} onChange={handleChange} aria-describedby="minutos_cierre-ayuda" />
            <p id="minutos_cierre-ayuda" className="hint">Si no marca la salida, pasado este tiempo el sistema la registra a la hora de salida.</p>
          </div>
        </div>
        <Options name="is_active" legend="¿Usar este horario?" value={form.is_active}
          onChange={(v) => setForm({ ...form, is_active: v })} opciones={[
            [true, 'Sí, activarlo', 'Reemplaza al horario activo'],
            [false, 'No, guardarlo', 'Queda inactivo para después'],
          ]} />
        {isEdit && (
          <DeleteZone label="Eliminar horario" question="¿Eliminar este horario? El horario activo no se puede eliminar." onDelete={remove} disabled={saving} />
        )}
        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Guardando…' : 'Guardar horario'}</button>
          <CancelButton to="/horarios" />
        </div>
      </form>
    </>
  )
}

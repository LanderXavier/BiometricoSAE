import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { formatDate, getErrorMessage } from '../api'
import { useAuth } from '../auth.jsx'
import ActivitiesForm from '../components/ActivitiesForm.jsx'
import { CancelButton, FormHeader, useDrawer } from '../components/Drawer.jsx'
import MaxHoursGate from '../components/MaxHoursGate.jsx'
import { ErrorMessage, Loading } from '../components/Status.jsx'

function FormError({ text, cancelTo }) {
  return (
    <>
      <ErrorMessage text={text} />
      <CancelButton to={cancelTo} />
    </>
  )
}

// Corregir o completar las actividades de una jornada existente
export function ActivityEditForm() {
  const { id } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [record, setRecord] = useState(null)
  const [max, setMax] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    api.get('/biometrico/actividades')
      .then((res) => {
        const found = res.data.find((r) => String(r.id) === id)
        if (!found) return setError('No se encontró esa jornada.')
        if (found.user.id !== user.id) return setError('Solo puedes editar tus propias actividades.')
        if (found.estado === 'rechazado') return setError('Ese día sin timbrar fue rechazado.')
        setRecord(found)
        return api.get('/biometrico/horas-actividades', { params: { fecha: found.fecha } })
          .then((res2) => { if (active) setMax(res2.data.horas) })
      })
      .catch((err) => { if (active) setError(getErrorMessage(err)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [id, user.id])

  async function save(actividades) {
    await api.post(`/biometrico/${record.id}/actividades`, { actividades })
    const message = `Actividades del ${formatDate(record.fecha)} guardadas.`
    if (drawer) drawer.close(message)
    else navigate('/actividades', { state: { message } })
  }

  if (loading) return <Loading text="Cargando actividades…" />

  return (
    <>
      <FormHeader
        title={record ? `Actividades del ${formatDate(record.fecha)}` : 'Actividades'}
        back="/actividades"
        backText="Volver a actividades"
      />
      {error ? <FormError text={error} cancelTo="/actividades" /> : (
        <MaxHoursGate max={max} cancelTo="/actividades">
          <ActivitiesForm
            key={record.id} id={`editar-${record.id}`} max={max} initial={record.actividades}
            submitLabel="Guardar actividades" onSubmit={save} cancelTo="/actividades"
          />
        </MaxHoursGate>
      )}
    </>
  )
}

// Registrar un día que no se pudo timbrar; lo revisa el jefe o un administrador
export function MissedDayForm() {
  const { fecha } = useParams()
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [lugar, setLugar] = useState('domicilio')
  const [max, setMax] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    api.get('/biometrico/horas-actividades', { params: { fecha } })
      .then((res) => { if (active) setMax(res.data.horas) })
      .catch((err) => { if (active) setError(getErrorMessage(err)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [fecha])

  async function save(actividades) {
    await api.post('/biometrico/sin-timbrar', { fecha, lugar, actividades })
    const message = `Día ${formatDate(fecha)} enviado. Tu jefe o un administrador lo tiene que aprobar.`
    if (drawer) drawer.close(message)
    else navigate('/actividades', { state: { message } })
  }

  return (
    <>
      <FormHeader
        title={<>Registrar el <span className="fecha-pendiente">{formatDate(fecha)}</span> sin timbrar</>}
        meta="Lo aprueba tu jefe o un administrador."
        back="/actividades"
        backText="Volver a actividades"
      />
      {loading ? <Loading text="Revisando tus permisos de ese día…" /> : error ? (
        <FormError text={error} cancelTo="/actividades" />
      ) : (
        <MaxHoursGate max={max} cancelTo="/actividades">
          <ActivitiesForm
            key={fecha} id="nuevo" max={max} submitLabel="Enviar para aprobación"
            onSubmit={save} cancelTo="/actividades"
          >
            <div className="field">
              <label htmlFor="nuevo-lugar">Dónde trabajaste</label>
              <select id="nuevo-lugar" value={lugar} onChange={(e) => setLugar(e.target.value)}>
                <option value="domicilio">Domicilio</option>
                <option value="oficina">Oficina</option>
              </select>
            </div>
          </ActivitiesForm>
        </MaxHoursGate>
      )}
    </>
  )
}

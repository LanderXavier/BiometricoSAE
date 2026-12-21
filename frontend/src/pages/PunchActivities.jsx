import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import api, { formatDate, formatTime, getErrorMessage } from '../api'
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

// Actividades que se piden al marcar la salida de hoy
export function PunchSalidaForm() {
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [today, setToday] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.get('/biometrico/hoy')
      .then((res) => setToday(res.data))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [])

  async function save(actividades) {
    const res = await api.post('/biometrico/timbrar', {
      lugar: today.registro?.lugar ?? 'oficina',
      actividades,
    })
    const timbrado = { text: 'Salida registrada', time: formatTime(res.data.salida), extra: '' }
    if (drawer) drawer.close(undefined, undefined, { timbrado })
    else navigate('/timbrar', { replace: true, state: { timbrado } })
  }

  if (loading) return <Loading text="Cargando tu jornada…" />

  let unavailable = ''
  if (!today?.horario) unavailable = 'No hay un horario activo. Pide al administrador que configure uno en Horarios.'
  else if (today.siguiente !== 'salida') unavailable = 'No hay una salida pendiente por registrar.'

  return (
    <>
      <FormHeader
        title="Actividades de hoy"
        meta="Se guardan al registrar la salida."
        back="/timbrar"
        backText="Volver a Timbrar"
      />
      {error || unavailable ? <FormError text={error || unavailable} cancelTo="/timbrar" /> : (
        <MaxHoursGate max={today.horas_actividades} cancelTo="/timbrar">
          <ActivitiesForm
            id="hoy" max={today.horas_actividades} submitLabel="Registrar salida"
            onSubmit={save} cancelTo="/timbrar"
          />
        </MaxHoursGate>
      )}
    </>
  )
}

// Completar las actividades de una jornada que quedó cerrada sin ellas
export function PunchPendingForm() {
  const { id } = useParams()
  const navigate = useNavigate()
  const drawer = useDrawer()
  const [pending, setPending] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.get('/biometrico/hoy')
      .then((res) => {
        const found = (res.data.pendientes || []).find((p) => String(p.registro.id) === id)
        if (found) setPending(found)
        else setError('No se encontró esa jornada pendiente.')
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [id])

  async function save(actividades) {
    await api.post(`/biometrico/${pending.registro.id}/actividades`, { actividades })
    const message = `Actividades del ${formatDate(pending.registro.fecha)} guardadas.`
    if (drawer) drawer.close(message)
    else navigate('/timbrar', { replace: true, state: { message } })
  }

  if (loading) return <Loading text="Cargando la jornada pendiente…" />

  const record = pending?.registro

  return (
    <>
      <FormHeader
        title={record
          ? <>Actividades pendientes del <span className="fecha-pendiente">{formatDate(record.fecha)}</span></>
          : 'Actividades pendientes'}
        meta={record ? 'Registra lo que hiciste para que ese día quede confirmado.' : undefined}
        back="/timbrar"
        backText="Volver a Timbrar"
      />
      {error || !record ? <FormError text={error || 'No se encontró esa jornada pendiente.'} cancelTo="/timbrar" /> : (
        <MaxHoursGate max={pending.horas_actividades} cancelTo="/timbrar">
          <ActivitiesForm
            key={record.id} id={`pend-${record.id}`} max={pending.horas_actividades}
            submitLabel="Guardar actividades" onSubmit={save} cancelTo="/timbrar"
          />
        </MaxHoursGate>
      )}
    </>
  )
}

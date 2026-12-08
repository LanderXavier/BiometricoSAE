import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { getErrorMessage } from '../api'
import { useAuth } from '../auth.jsx'

export default function Login() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)

  if (loading) return <p className="page-loading" role="status">Cargando…</p>
  if (user) return <Navigate to="/" replace />

  async function handleSubmit(e) {
    e.preventDefault()
    if (!username.trim() || !password) {
      setError('Ingresa tu usuario y contraseña.')
      return
    }
    setSending(true)
    setError('')
    try {
      await login(username.trim(), password)
      navigate('/timbrar')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <main className="login-page">
      <form className="login-card" onSubmit={handleSubmit} noValidate>
        <h1>Biométrico SAE</h1>
        <p className="muted">Ingresa con tu usuario para registrar tu asistencia.</p>

        {error && <div className="alert alert-error" role="alert">{error}</div>}

        <label htmlFor="username">Usuario</label>
        <input id="username" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />

        <label htmlFor="password">Contraseña</label>
        <input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />

        <button type="submit" className="btn btn-primary btn-block" disabled={sending}>
          {sending ? 'Ingresando…' : 'Ingresar'}
        </button>
      </form>
    </main>
  )
}

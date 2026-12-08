import { createContext, useContext, useEffect, useState } from 'react'
import api, { refreshAccessToken, setAccessToken } from './api'

const AuthContext = createContext(null)

// La ultima actividad se guarda en localStorage para que el limite sobreviva a cerrar el navegador
// o apagar el equipo, y para que todas las pestañas compartan el mismo reloj
const IDLE_LIMIT_MS = 30 * 60 * 1000
const LAST_ACTIVITY = 'lastActivity'
const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'mousemove', 'scroll', 'touchstart']

const markActivity = () => localStorage.setItem(LAST_ACTIVITY, String(Date.now()))
const isIdle = () => Date.now() - Number(localStorage.getItem(LAST_ACTIVITY) || Date.now()) > IDLE_LIMIT_MS

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  // Al abrir o recargar la app, si la cookie de refresh sigue valida se recupera la sesion
  useEffect(() => {
    if (isIdle()) {
      // Llamar a logout tambien anula el refresh token en el servidor
      api.post('/auth/logout').catch(() => {}).finally(() => setLoading(false))
      return
    }
    refreshAccessToken()
      .then(markActivity)
      .then(() => api.get('/auth/me'))
      .then((res) => setUser(res.data))
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [])

  async function login(username, password) {
    const form = new URLSearchParams({ username, password })
    const res = await api.post('/auth/login', form)
    setAccessToken(res.data.access_token)
    markActivity()
    const me = await api.get('/auth/me')
    setUser(me.data)
  }

  async function logout() {
    try {
      await api.post('/auth/logout')
    } finally {
      setAccessToken(null)
      setUser(null)
    }
  }

  // Solo cuenta la actividad del usuario; las consultas automaticas no la renuevan
  useEffect(() => {
    if (!user) return
    ACTIVITY_EVENTS.forEach((e) => window.addEventListener(e, markActivity, { passive: true }))
    const timer = setInterval(() => { if (isIdle()) logout() }, 30 * 1000)
    return () => {
      ACTIVITY_EVENTS.forEach((e) => window.removeEventListener(e, markActivity))
      clearInterval(timer)
    }
  }, [user])

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}

// Service worker: muestra los avisos de Web Push aunque la app esté cerrada (como WhatsApp)
self.addEventListener('push', (event) => {
  const d = event.data ? event.data.json() : {}
  event.waitUntil(self.registration.showNotification(d.titulo || 'Biométrico SAE', {
    body: d.cuerpo || 'Tienes una notificación nueva.',
    icon: '/icon-192.png',
    badge: '/badge.png',
    data: { url: d.url || '/' },
  }))
})

// Al tocar el aviso: si la app ya está abierta se trae al frente; si no, se abre
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = new URL(event.notification.data?.url || '/', self.location.origin).href
  event.waitUntil((async () => {
    const ventanas = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const abierta = ventanas.find((c) => c.url.startsWith(self.location.origin))
    if (!abierta) return self.clients.openWindow(url)
    await abierta.focus()
    try { await abierta.navigate(url) } catch { /* la pestaña no la controla este service worker: basta con traerla al frente */ }
  })())
})

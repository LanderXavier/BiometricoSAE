import { useEffect } from 'react'

// Menús desplegables de la barra: se cierran con Esc o con un clic/toque fuera de ellos
export default function useCerrarFuera(ref, open, cerrar) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && cerrar()
    const onClick = (e) => !ref.current?.contains(e.target) && cerrar()
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onClick)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onClick)
    }
  }, [ref, open, cerrar])
}

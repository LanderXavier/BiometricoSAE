import { useEffect } from 'react'

// Menús desplegables de la barra: se cierran con Esc o con un clic/toque fuera de ellos
export default function useClickOutside(ref, open, close) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && close()
    const onClick = (e) => !ref.current?.contains(e.target) && close()
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onClick)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onClick)
    }
  }, [ref, open, close])
}

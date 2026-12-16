// Celular: cada fila se ve en una línea (fecha + resumen) y al tocarla se despliega el detalle. En PC, solo la fecha
export default function RowToggle({ open, onToggle, fecha, children }) {
  return (
    <>
      <span className="solo-pc">{fecha}</span>
      <button type="button" className="fila-toggle solo-movil" aria-expanded={open} onClick={onToggle}>
        <span className="fila-fecha num">{fecha}</span>
        <span className="fila-resumen">{children}</span>
      </button>
    </>
  )
}

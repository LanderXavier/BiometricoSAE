// Selector de PDF: recuadro grande para el dedo en vez del "Choose File" del navegador (sale en inglés y diminuto)
export default function FilePicker({ id, label, hint, file, onChange, required, autoFocus }) {
  return (
    <div className="field">
      <p id={`${id}-titulo`} className="file-titulo">{label}</p>
      <label htmlFor={id} className={`file-picker${file ? ' con-archivo' : ''}`}>
        <input id={id} type="file" accept="application/pdf,.pdf" className="sr-only" required={required} autoFocus={autoFocus}
          aria-labelledby={`${id}-titulo`} aria-describedby={`${id}-ayuda`}
          onChange={(e) => onChange(e.target.files[0] || null)} />
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M14 3v5h5" /></svg>
        <span className="file-nombre">{file ? file.name : 'Toca para elegir el PDF'}</span>
        <span className="file-accion" aria-hidden="true">{file ? 'Cambiar' : 'Elegir'}</span>
      </label>
      <p id={`${id}-ayuda`} className="hint">{hint}</p>
    </div>
  )
}

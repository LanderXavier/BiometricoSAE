// Opciones grandes tipo tarjeta (más fáciles de tocar en el celular que un checkbox).
// opciones: [[valor, título, descripción]]; el valor puede ser texto o true/false.
export default function Opciones({ name, legend, value, onChange, opciones, disabled }) {
  return (
    <fieldset className="opciones" disabled={disabled}>
      <legend>{legend}</legend>
      {opciones.map(([valor, titulo, desc]) => (
        <label key={String(valor)} className="opcion">
          <input type="radio" name={name} checked={value === valor} onChange={() => onChange(valor)} />
          <span className="opcion-titulo">{titulo}</span>
          {desc && <span className="opcion-desc">{desc}</span>}
        </label>
      ))}
    </fieldset>
  )
}

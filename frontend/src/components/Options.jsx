// Opciones grandes tipo tarjeta (más fáciles de tocar en el celular que un checkbox).
// opciones: [[valor, título, descripción]]; el valor puede ser texto o true/false.
export default function Options({ name, legend, value, onChange, opciones: options, disabled }) {
  return (
    <fieldset className="opciones" disabled={disabled}>
      <legend>{legend}</legend>
      {options.map(([val, heading, desc]) => (
        <label key={String(val)} className="opcion">
          <input type="radio" name={name} checked={value === val} onChange={() => onChange(val)} />
          <span className="opcion-titulo">{heading}</span>
          {desc && <span className="opcion-desc">{desc}</span>}
        </label>
      ))}
    </fieldset>
  )
}

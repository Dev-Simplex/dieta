/** Escolher uma entre poucas: pastilha deslizante, o controle mais amigável que existe. */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  columns,
  label,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
  columns?: number;
  label?: string;
}) {
  return (
    <div
      className="seg"
      role="group"
      aria-label={label}
      style={{ gridTemplateColumns: `repeat(${columns ?? options.length}, 1fr)` }}
    >
      {options.map((o) => (
        <button key={o.value} aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

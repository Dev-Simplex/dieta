/** Campo numérico que aceita vírgula.
 *
 *  Com `type="number"` o navegador recusa a vírgula que o teclado pt-BR entrega:
 *  `e.target.value` volta vazio, `Number("")` é 0 e o campo zerava no meio da
 *  digitação — quem tentava 12,5 g via 0. Aqui o texto é do campo, o número é de
 *  quem chama, e digitação parcial ("12," ou "") não derruba o valor anterior.
 */
import { useEffect, useState } from "react";

export function paraNumero(t: string): number | null {
  const s = t.replace(",", ".").trim();
  if (s === "") return null;
  const n = Number(s);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

const emTexto = (n: number) => String(n).replace(".", ",");

type Props = Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  value: number;
  onChange: (n: number) => void;
};

export function CampoNumero({ value, onChange, ...resto }: Props) {
  const [texto, setTexto] = useState(() => emTexto(value));

  // valor mudado de fora (botões do contador, resposta do servidor): o texto acompanha,
  // mas sem reescrever o que a pessoa está digitando se o número já é o mesmo
  useEffect(() => {
    setTexto((atual) => (paraNumero(atual) === value ? atual : emTexto(value)));
  }, [value]);

  return (
    <input
      {...resto}
      type="text"
      inputMode="decimal"
      value={texto}
      onChange={(e) => {
        setTexto(e.target.value);
        const n = paraNumero(e.target.value);
        if (n !== null) onChange(n);
      }}
    />
  );
}

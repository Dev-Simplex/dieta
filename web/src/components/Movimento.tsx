/** O movimento do exercício: dois desenhos (o começo e o fim) que se alternam como um GIF curto.
 *
 *  Os desenhos são da Everkinetic (CC-BY-SA 4.0, ver `NOTICE.md`) e vêm do próprio app, em
 *  `/exercicios/`. São só o traço, em preto: cada camada é uma máscara pintada com a cor de tinta
 *  do tema, então o mesmo arquivo serve ao claro e ao escuro. Exercício sem desenho (e o da
 *  pessoa) não mostra nada, nem um desenho genérico.
 *
 *  A figura só pede os arquivos quando entra na tela; antes disso ela ocupa o lugar vazio, para a
 *  linha não pular. A alternância é CSS (`.movimento` no `index.css`); com movimento reduzido fica
 *  só o primeiro desenho, parado. É enfeite: o nome do exercício já está escrito ao lado.
 */
import { useEffect, useRef, useState } from "react";
import { desenhoDe } from "../lib/movimento";

const arquivo = (id: string, fase: 1 | 2) => `url(/exercicios/${id}-${fase}.svg)`;

export function Movimento({ externalId, tamanho = 56 }: { externalId: string | null; tamanho?: number }) {
  const id = desenhoDe(externalId);
  const caixa = useRef<HTMLSpanElement>(null);
  // sem IntersectionObserver (navegador muito velho) a figura já entra carregada
  const [visivel, setVisivel] = useState(() => typeof IntersectionObserver === "undefined");

  useEffect(() => {
    const el = caixa.current;
    if (!el || visivel) return;
    const olho = new IntersectionObserver(
      (entradas) => {
        if (entradas.some((e) => e.isIntersecting)) {
          setVisivel(true);
          olho.disconnect();
        }
      },
      { rootMargin: "80px" },
    );
    olho.observe(el);
    return () => olho.disconnect();
  }, [id, visivel]);

  if (!id) return null;

  return (
    <span ref={caixa} className="movimento" style={{ width: tamanho, height: tamanho }} aria-hidden="true">
      {visivel && (
        <>
          <span className="movimento-fase" style={{ maskImage: arquivo(id, 1), WebkitMaskImage: arquivo(id, 1) }} />
          <span
            className="movimento-fase movimento-fase-2"
            style={{ maskImage: arquivo(id, 2), WebkitMaskImage: arquivo(id, 2) }}
          />
        </>
      )}
    </span>
  );
}

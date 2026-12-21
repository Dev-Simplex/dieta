/** Mapa muscular: frente e costas pintadas pelas séries feitas nos últimos 7 dias (issue #4).
 *
 *  A conta é da API (`GET /training/muscle-map`); aqui só se pinta. Os caminhos SVG vêm do MuscleMap
 *  (MIT, ver NOTICE.md) e carregam sob demanda, só o desenho do sexo do perfil. A cor nunca é a única
 *  pista: a legenda e a lista em texto trazem músculo, séries e faixa.
 */
import { useQuery } from "@tanstack/react-query";
import { get } from "../lib/api";
import { dayMonth } from "../lib/format";
import type { MuscleMap } from "../lib/types";

type Faixa = 0 | 1 | 2 | 3;
type Lado = { viewBox: string; parts: { region: string; d: string[]; overlay?: boolean }[] };
type Desenho = { front: Lado; back: Lado };

const FAIXAS: { faixa: Faixa; nome: string; regra: string }[] = [
  { faixa: 0, nome: "Sem série", regra: "0" },
  { faixa: 1, nome: "Pouco", regra: "menos de 10" },
  { faixa: 2, nome: "Bom", regra: "10 a 20" },
  { faixa: 3, nome: "Muito", regra: "mais de 20" },
];
const faixaInfo = (faixa: Faixa) => FAIXAS.find((f) => f.faixa === faixa)!;
const rotuloDe = (regiao: string) => ROTULO[regiao] ?? regiao;

/** 0 neutro; >0 e <10 pouco; 10 a 20 bom; >20 muito. */
function faixaDe(series: number): Faixa {
  if (series <= 0) return 0;
  if (series < 10) return 1;
  return series <= 20 ? 2 : 3;
}

const ROTULO: Record<string, string> = {
  abs: "Abdômen",
  adductors: "Adutores",
  biceps: "Bíceps",
  calves: "Panturrilhas",
  chest: "Peito",
  deltoids: "Ombros",
  forearm: "Antebraço",
  gluteal: "Glúteos",
  hamstring: "Posteriores da coxa",
  "lower-back": "Lombar",
  neck: "Pescoço",
  obliques: "Oblíquos",
  quadriceps: "Quadríceps",
  rhomboids: "Romboides",
  "rotator-cuff": "Manguito rotador",
  serratus: "Serrátil",
  tibialis: "Canelas",
  trapezius: "Trapézio",
  triceps: "Tríceps",
  "upper-back": "Dorsal e costas",
};

const DESENHOS: Record<MuscleMap["sex"], () => Promise<{ default: Desenho }>> = {
  male: () => import("../lib/musclemap/male.json") as Promise<{ default: Desenho }>,
  female: () => import("../lib/musclemap/female.json") as Promise<{ default: Desenho }>,
};

const numero = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const seriesTxt = (n: number) => `${numero.format(n)} ${n === 1 ? "série" : "séries"}`;

function Boneco({ lado, titulo, regions }: { lado: Lado; titulo: string; regions: Record<string, number> }) {
  return (
    <figure className="mapa-boneco">
      <svg viewBox={lado.viewBox} role="img" aria-label={`Corpo ${titulo}, músculos pintados pelas séries dos últimos 7 dias`}>
        {lado.parts.map((p, i) => {
          const valor = regions[p.region] ?? 0;
          // região de sobreposição só aparece com valor; nada herda a cor do pai
          if (p.overlay && valor <= 0) return null;
          return (
            <g key={`${p.region}-${i}`} className={`mm mm-${faixaDe(valor)}`}>
              {p.d.map((d, j) => (
                <path key={j} d={d} />
              ))}
            </g>
          );
        })}
      </svg>
      <figcaption>{titulo}</figcaption>
    </figure>
  );
}

export function MapaMuscular() {
  const mapa = useQuery({ queryKey: ["training-muscle-map"], queryFn: () => get<MuscleMap>("/training/muscle-map") });
  const sexo = mapa.data?.sex;
  const desenho = useQuery({
    queryKey: ["muscle-drawing", sexo],
    queryFn: async () => (await DESENHOS[sexo!]()).default,
    enabled: !!sexo,
    staleTime: Infinity,
  });

  const regions = mapa.data?.regions ?? {};
  const lista = Object.entries(regions).sort(
    (a, b) => b[1] - a[1] || rotuloDe(a[0]).localeCompare(rotuloDe(b[0]), "pt-BR"),
  );
  const fora = mapa.data?.unmapped_sets ?? 0;
  const vazio = mapa.isSuccess && lista.length === 0 && fora === 0;

  return (
    <section className="card card-pad mt-4 enter mapa-muscular" aria-label="músculos nos últimos 7 dias">
      <div className="flex items-baseline justify-between gap-3">
        <h2 style={{ fontSize: 17, fontWeight: 800 }}>Músculos nos últimos 7 dias</h2>
        {mapa.data && (
          <span className="num" style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}>
            {dayMonth(mapa.data.from)} a {dayMonth(mapa.data.to)}
          </span>
        )}
      </div>

      {mapa.isError && !mapa.data ? (
        <p className="mapa-aviso" role="alert">
          Não foi possível carregar o mapa muscular.
        </p>
      ) : (
        <>
          {desenho.data ? (
            <div className="mapa-bonecos">
              <Boneco lado={desenho.data.front} titulo="de frente" regions={regions} />
              <Boneco lado={desenho.data.back} titulo="de costas" regions={regions} />
            </div>
          ) : desenho.isError ? (
            <p className="mapa-aviso" role="alert">
              Não foi possível carregar o desenho do corpo.
            </p>
          ) : (
            <div className="skeleton mt-3" style={{ height: 300 }} />
          )}

          <ul className="mapa-legenda" aria-label="legenda">
            {FAIXAS.map((f) => (
              <li key={f.faixa}>
                <span className={`mm-chip mm-${f.faixa}`} aria-hidden="true" />
                <span>
                  <strong>{f.nome}</strong> <span className="num">{f.regra}</span>
                </span>
              </li>
            ))}
          </ul>

          {vazio && <p className="mapa-aviso">Nenhuma série nos últimos 7 dias.</p>}

          {lista.length > 0 && (
            <ul className="mapa-lista" aria-label="séries por músculo">
              {lista.map(([regiao, n]) => {
                const faixa = faixaInfo(faixaDe(n));
                return (
                  <li key={regiao}>
                    <span className={`mm-chip mm-${faixa.faixa}`} aria-hidden="true" />
                    <span className="mapa-musculo">{rotuloDe(regiao)}</span>
                    <span className="num mapa-series">{seriesTxt(n)}</span>
                    <span className="mapa-faixa">{faixa.nome.toLowerCase()}</span>
                  </li>
                );
              })}
            </ul>
          )}

          {fora > 0 && (
            <p className="mapa-fora">
              <span className="num">{fora}</span> {fora === 1 ? "série fora do boneco" : "séries fora do boneco"}{" "}
              (cardio, pés e exercícios sem músculo definido, como os seus de “pernas”)
            </p>
          )}
          <p className="mapa-credito">
            Desenho do corpo:{" "}
            <a
              href="https://github.com/melihcolpan/MuscleMap"
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--brand-on-card)", textDecoration: "underline" }}
            >
              MuscleMap
            </a>
            , de Melih Colpan (licença MIT)
          </p>
        </>
      )}
    </section>
  );
}

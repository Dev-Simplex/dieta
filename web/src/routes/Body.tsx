/** Corpo: o peso com tendência, as medidas e o que mudou desde a última vez. */
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, post } from "../lib/api";
import type { BodySummary, Measurement, WeightSeries } from "../lib/types";
import { dayMonth, fullDate, grams as fmtGrams, todayISO } from "../lib/format";
import { ScreenHeader } from "../components/ScreenHeader";
import { WeightChart } from "../components/WeightChart";
import { CountUp } from "../components/CountUp";
import { Sheet } from "../components/Sheet";
import { CampoNumero } from "../components/CampoNumero";
import { IconMinus, IconPlus, IconPlusCircle } from "../lib/icons";

/** As medidas na ordem em que a fita passa pelo corpo, de cima para baixo. */
const MEDIDAS = [
  { key: "neck_cm", nome: "Pescoço" },
  { key: "chest_cm", nome: "Peito" },
  { key: "waist_cm", nome: "Cintura" },
  { key: "abdomen_cm", nome: "Abdômen" },
  { key: "hips_cm", nome: "Quadril" },
  { key: "arm_l_cm", nome: "Braço esq." },
  { key: "arm_r_cm", nome: "Braço dir." },
  { key: "thigh_l_cm", nome: "Coxa esq." },
  { key: "thigh_r_cm", nome: "Coxa dir." },
  { key: "calf_cm", nome: "Panturrilha" },
] as const;

type Campo = (typeof MEDIDAS)[number]["key"];

export default function Body() {
  const qc = useQueryClient();
  const [pesar, setPesar] = useState(false);
  const [medir, setMedir] = useState(false);
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setActionSlot(document.getElementById("action-slot")), []);

  const resumo = useQuery({ queryKey: ["body-summary"], queryFn: () => get<BodySummary>("/body/summary") });
  const pesos = useQuery({ queryKey: ["body-weight"], queryFn: () => get<WeightSeries>("/body/weight?n=120") });
  const medidas = useQuery({
    queryKey: ["body-measurements"],
    queryFn: () => get<{ items: Measurement[] }>("/body/measurements?n=24"),
  });

  const recarrega = () => {
    for (const k of ["body-summary", "body-weight", "body-measurements"]) {
      qc.invalidateQueries({ queryKey: [k] });
    }
  };

  const s = resumo.data;
  const variacao = s?.weekly_change_kg ?? null;

  return (
    <>
      <ScreenHeader title="Corpo" sub="peso, medidas e o que mudou" />

      <main className="mx-auto px-4 pb-36" style={{ maxWidth: 560, marginTop: -14 }}>
        {/* peso e tendência */}
        <section className="card card-pad enter" aria-label="peso">
          {resumo.isPending ? (
            <div className="grid gap-3">
              <div className="skeleton" style={{ height: 48 }} />
              <div className="skeleton" style={{ height: 120 }} />
            </div>
          ) : s?.last_weight ? (
            <>
              <div className="flex items-end justify-between gap-3">
                <div>
                  <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ink-2)" }}>Tendência de hoje</div>
                  <div className="flex items-baseline gap-1.5" style={{ paddingTop: 2 }}>
                    <CountUp
                      value={s.trend_kg ?? s.last_weight.kg}
                      format={(n) => fmtGrams(n, 1)}
                      className="num"
                      style={{ fontSize: 40, fontWeight: 800, lineHeight: 1, letterSpacing: "-0.02em" }}
                    />
                    <span style={{ fontSize: 16, fontWeight: 700, color: "var(--ink-2)" }}>kg</span>
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  {variacao != null && (
                    <span className="pill num">
                      {variacao > 0 ? <IconPlus size={13} /> : variacao < 0 ? <IconMinus size={13} /> : null}
                      {fmtGrams(Math.abs(variacao), 1)} kg na semana
                    </span>
                  )}
                  <div className="num" style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-3)", paddingTop: 6 }}>
                    balança: {fmtGrams(s.last_weight.kg, 1)} kg · {dayMonth(s.last_weight.date)}
                  </div>
                </div>
              </div>

              <div className="pt-3">
                {pesos.data ? <WeightChart days={pesos.data.days} /> : <div className="skeleton" style={{ height: 120 }} />}
              </div>

              <div
                className="grid gap-2 mt-3"
                style={{ gridTemplateColumns: "repeat(3, 1fr)", borderTop: "1px solid var(--line)", paddingTop: 12 }}
              >
                <Bloco titulo="IMC" valor={s.bmi == null ? "—" : fmtGrams(s.bmi, 1)} />
                <Bloco
                  titulo="Gordura"
                  valor={
                    s.last_measurement?.body_fat_pct == null
                      ? "—"
                      : `${fmtGrams(s.last_measurement.body_fat_pct, 1)}%`
                  }
                />
                <Bloco titulo="Pesagens" valor={String(s.weighings)} />
              </div>
            </>
          ) : (
            <div className="grid gap-2">
              <h2 style={{ fontSize: 17, fontWeight: 800 }}>Sem pesagem ainda</h2>
              <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
                A primeira pesagem começa a série. A partir da segunda o app mostra a tendência — que é o
                número que responde se está funcionando, não a balança do dia.
              </p>
            </div>
          )}
        </section>

        {/* medidas */}
        <section className="card mt-4 enter" aria-label="medidas">
          <div className="card-pad flex items-baseline justify-between" style={{ paddingBottom: 8 }}>
            <h2 style={{ fontSize: 17, fontWeight: 800 }}>Medidas</h2>
            <button className="btn btn-brand-ghost btn-sm" onClick={() => setMedir(true)}>
              + medida
            </button>
          </div>
          {medidas.isPending ? (
            <div className="px-4 pb-4">
              <div className="skeleton" style={{ height: 60 }} />
            </div>
          ) : medidas.data && medidas.data.items.length > 0 ? (
            <MedidasTabela itens={medidas.data.items} onApagar={recarrega} />
          ) : (
            <p className="px-4 pb-4" style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
              Nenhuma medida ainda. Pescoço, cintura e abdômen já bastam para o app calcular a % de gordura
              pela fórmula da Marinha.
            </p>
          )}
        </section>

        <p className="pt-4" style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13 }}>
          A tendência é média móvel das pesagens e serve só para ler o resultado: ela não mexe na sua meta.
          Quem muda a meta é você, em Ajustes.
        </p>
      </main>

      {actionSlot &&
        createPortal(
          <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => setPesar(true)}>
            <IconPlusCircle size={20} /> Pesar hoje
          </button>,
          actionSlot,
        )}

      {pesar && (
        <PesarSheet
          atual={resumo.data?.last_weight?.kg ?? 80}
          onClose={() => setPesar(false)}
          onPronto={() => {
            recarrega();
            setPesar(false);
          }}
        />
      )}

      {medir && (
        <MedidaSheet
          base={medidas.data?.items[0]}
          onClose={() => setMedir(false)}
          onPronto={() => {
            recarrega();
            setMedir(false);
          }}
        />
      )}
    </>
  );
}

function Bloco({ titulo, valor }: { titulo: string; valor: string }) {
  return (
    <div style={{ background: "var(--card-2)", borderRadius: 14, padding: "9px 10px" }}>
      <div style={{ fontSize: 11.5, fontWeight: 800, color: "var(--ink-3)" }}>{titulo}</div>
      <div className="num" style={{ fontSize: 17, fontWeight: 800, paddingTop: 2 }}>
        {valor}
      </div>
    </div>
  );
}

/** A tabela mostra a última medida e, ao lado, quanto ela mudou desde a anterior. */
function MedidasTabela({ itens, onApagar }: { itens: Measurement[]; onApagar: () => void }) {
  const [aberta, setAberta] = useState(0);
  const atual = itens[aberta];
  const anterior = itens[aberta + 1];

  const remover = useMutation({
    mutationFn: (id: string) => del(`/body/measurements/${id}`),
    onSuccess: () => {
      setAberta(0);
      onApagar();
    },
  });

  return (
    <>
      {itens.length > 1 && (
        <div className="flex flex-wrap gap-2 px-4 pb-3">
          {itens.slice(0, 6).map((m, i) => (
            <button
              key={m.id}
              className={`btn btn-sm btn-pill${i === aberta ? " btn-primary" : ""}`}
              onClick={() => setAberta(i)}
            >
              <span className="num">{dayMonth(m.date)}</span>
            </button>
          ))}
        </div>
      )}

      <div className="px-4">
        {atual.body_fat_pct != null && (
          <div className="food-row" style={{ alignItems: "center" }}>
            <span className="food-name">% de gordura (Marinha)</span>
            <span className="num food-kcal">{fmtGrams(atual.body_fat_pct, 1)}%</span>
          </div>
        )}
        {MEDIDAS.map(({ key, nome }) => {
          const v = atual[key as Campo];
          if (v == null) return null;
          const antes = anterior?.[key as Campo];
          const delta = antes == null ? null : v - antes;
          return (
            <div key={key} className="food-row" style={{ alignItems: "center" }}>
              <span className="food-name">{nome}</span>
              <span style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                <span className="num food-kcal">{fmtGrams(v, 1)} cm</span>
                {delta != null && delta !== 0 && (
                  <span
                    className="num block"
                    style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}
                  >
                    {delta > 0 ? "+" : "−"}
                    {fmtGrams(Math.abs(delta), 1)} desde {dayMonth(anterior.date)}
                  </span>
                )}
              </span>
            </div>
          );
        })}
      </div>

      <div className="flex items-center justify-between gap-3 px-4 py-3">
        <span style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-3)" }}>
          medida de {fullDate(atual.date)}
        </span>
        <button className="btn btn-danger btn-sm" disabled={remover.isPending} onClick={() => remover.mutate(atual.id)}>
          apagar
        </button>
      </div>
    </>
  );
}

function PesarSheet({
  atual,
  onClose,
  onPronto,
}: {
  atual: number;
  onClose: () => void;
  onPronto: () => void;
}) {
  const [kg, setKg] = useState(atual);
  const [quando, setQuando] = useState(todayISO());
  const salvar = useMutation({
    mutationFn: () => post("/body/weight", { date: quando, kg }),
    onSuccess: onPronto,
  });

  return (
    <Sheet
      title="Pesar"
      subtitle="uma pesagem por dia; repetir o dia corrige o valor"
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={kg <= 0 || salvar.isPending}
          onClick={() => salvar.mutate()}
        >
          {salvar.isPending ? "Salvando…" : "Salvar"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4">
        <div className="card-pad" style={{ background: "var(--card-2)", borderRadius: "var(--radius-card)" }}>
          <div className="flex items-center justify-between gap-3">
            <button
              aria-label="menos cem gramas"
              onClick={() => setKg((k) => Math.max(0, Math.round((k - 0.1) * 10) / 10))}
              style={redondo}
            >
              <IconMinus size={22} />
            </button>
            <label className="grid justify-items-center flex-1">
              <CampoNumero
                className="num"
                style={{
                  width: "100%",
                  textAlign: "center",
                  fontSize: 38,
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  background: "none",
                  border: 0,
                  outline: "none",
                  color: "var(--ink)",
                }}
                value={kg}
                onChange={setKg}
                aria-label="quilos"
              />
              <span style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-3)", marginTop: -4 }}>quilos</span>
            </label>
            <button
              aria-label="mais cem gramas"
              onClick={() => setKg((k) => Math.round((k + 0.1) * 10) / 10)}
              style={redondo}
            >
              <IconPlus size={22} />
            </button>
          </div>
        </div>

        <label className="grid gap-1.5">
          <span className="fld-label">Dia</span>
          <input
            className="field num"
            type="date"
            value={quando}
            max={todayISO()}
            onChange={(e) => setQuando(e.target.value)}
          />
        </label>

        {salvar.isError && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
            {(salvar.error as Error).message}
          </p>
        )}
      </div>
    </Sheet>
  );
}

const redondo = {
  width: 52,
  height: 52,
  borderRadius: 999,
  display: "grid",
  placeItems: "center",
  background: "var(--card)",
  border: "1.5px solid var(--line-strong)",
  color: "var(--ink)",
} as const;

function MedidaSheet({
  base,
  onClose,
  onPronto,
}: {
  base?: Measurement;
  onClose: () => void;
  onPronto: () => void;
}) {
  // a última medida entra como ponto de partida: fita de novo no mesmo lugar,
  // e o que não mudou não precisa ser digitado outra vez
  const [valores, setValores] = useState<Record<string, string>>(() =>
    Object.fromEntries(MEDIDAS.map(({ key }) => [key, base?.[key as Campo] == null ? "" : String(base[key as Campo])])),
  );
  const [quando, setQuando] = useState(todayISO());

  const salvar = useMutation({
    mutationFn: () =>
      post("/body/measurements", {
        date: quando,
        ...Object.fromEntries(
          Object.entries(valores).map(([k, v]) => [k, v.trim() === "" ? null : Number(v.replace(",", "."))]),
        ),
      }),
    onSuccess: onPronto,
  });

  const algum = Object.values(valores).some((v) => v.trim() !== "");

  return (
    <Sheet
      title="Medidas"
      subtitle="fita no mesmo lugar, de manhã; deixe em branco o que não mediu"
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={!algum || salvar.isPending}
          onClick={() => salvar.mutate()}
        >
          {salvar.isPending ? "Salvando…" : "Salvar"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-3 overflow-y-auto">
        <label className="grid gap-1.5">
          <span className="fld-label">Dia</span>
          <input
            className="field num"
            type="date"
            value={quando}
            max={todayISO()}
            onChange={(e) => setQuando(e.target.value)}
          />
        </label>

        <div className="grid gap-2.5" style={{ gridTemplateColumns: "1fr 1fr" }}>
          {MEDIDAS.map(({ key, nome }) => (
            <label key={key} className="grid gap-1.5">
              <span className="fld-label">{nome} (cm)</span>
              <input
                className="field num"
                inputMode="decimal"
                value={valores[key]}
                placeholder="—"
                onChange={(e) => setValores((v) => ({ ...v, [key]: e.target.value }))}
              />
            </label>
          ))}
        </div>

        <p style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 12.5 }}>
          Com pescoço, abdômen (ou cintura) e — para mulheres — o quadril, o app calcula a % de gordura pela
          fórmula da Marinha.
        </p>

        {salvar.isError && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
            {(salvar.error as Error).message}
          </p>
        )}
      </div>
    </Sheet>
  );
}

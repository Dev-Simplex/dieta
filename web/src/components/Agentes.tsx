/** Agentes conectados: a chave que o Hermes usa para falar com o app.
 *
 *  A chave aparece **uma vez**, no momento em que nasce. Depois o servidor só tem o
 *  hash — nem ele consegue mostrar de novo. Por isso a tela insiste para copiar
 *  agora, e revogar é um toque quando algo cheira mal.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, post } from "../lib/api";
import type { AgentKey } from "../lib/types";
import { fullDate } from "../lib/format";
import { Sheet } from "./Sheet";
import { IconCheck } from "../lib/icons";

const ESCOPOS: { valor: string; nome: string; explica: string }[] = [
  { valor: "read", nome: "Ler", explica: "ver o dia, o saldo e se um alimento cabe" },
  { valor: "write:diary", nome: "Registrar comida", explica: "lançar o que você comeu" },
  { valor: "write:body", nome: "Registrar peso", explica: "anotar pesagem e medidas" },
  { valor: "write:workout", nome: "Registrar treino", explica: "lançar séries e cargas" },
  {
    valor: "write:foods",
    nome: "Cadastrar alimento",
    explica: "buscar produto de marca e salvar na sua tabela — nunca na da casa",
  },
];

export function Agentes() {
  const [novo, setNovo] = useState(false);
  const lista = useQuery({ queryKey: ["agent-keys"], queryFn: () => get<AgentKey[]>("/agent-keys") });
  const ativas = (lista.data ?? []).filter((k) => !k.revoked_at);

  return (
    <>
      <section className="card mt-4 enter" aria-label="agentes conectados">
        <div className="card-pad flex items-baseline justify-between" style={{ paddingBottom: 6 }}>
          <h2 style={{ fontSize: 17, fontWeight: 800 }}>Agentes</h2>
          <button className="btn btn-brand-ghost btn-sm" onClick={() => setNovo(true)}>
            + conectar
          </button>
        </div>

        {ativas.length === 0 ? (
          <p className="px-4 pb-4" style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
            Nenhum agente conectado. Conectar cria uma chave para o seu assistente registrar comida,
            peso e treino por você — por texto, áudio ou foto — sem nunca mexer na sua meta.
          </p>
        ) : (
          <div className="px-4">
            {ativas.map((k) => (
              <LinhaChave key={k.id} chave={k} />
            ))}
          </div>
        )}
      </section>

      {novo && <NovaChaveSheet onClose={() => setNovo(false)} />}
    </>
  );
}

function LinhaChave({ chave }: { chave: AgentKey }) {
  const qc = useQueryClient();
  const [confirmar, setConfirmar] = useState(false);
  const revogar = useMutation({
    mutationFn: () => del(`/agent-keys/${chave.id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["agent-keys"] }),
  });

  return (
    <div className="food-row" style={{ alignItems: "center" }}>
      <span className="min-w-0">
        <span className="food-name block truncate">{chave.name}</span>
        <span className="food-sub">
          {chave.scopes.map((s) => ESCOPOS.find((e) => e.valor === s)?.nome ?? s).join(" · ")}
          {chave.last_used_at ? ` · usada em ${fullDate(chave.last_used_at.slice(0, 10))}` : " · nunca usada"}
        </span>
      </span>
      {confirmar ? (
        <span className="flex gap-2">
          <button className="btn btn-danger btn-sm" disabled={revogar.isPending} onClick={() => revogar.mutate()}>
            revogar mesmo
          </button>
          <button className="btn btn-ghost btn-sm" onClick={() => setConfirmar(false)}>
            não
          </button>
        </span>
      ) : (
        <button className="btn btn-ghost btn-sm" onClick={() => setConfirmar(true)}>
          revogar
        </button>
      )}
    </div>
  );
}

function NovaChaveSheet({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [nome, setNome] = useState("Hermes");
  const [escopos, setEscopos] = useState<string[]>(["read", "write:diary"]);
  const [criada, setCriada] = useState<AgentKey | null>(null);
  const [copiada, setCopiada] = useState(false);

  const criar = useMutation({
    mutationFn: () => post<AgentKey>("/agent-keys", { name: nome.trim(), scopes: escopos }),
    onSuccess: (k) => {
      setCriada(k);
      qc.invalidateQueries({ queryKey: ["agent-keys"] });
    },
  });

  if (criada?.key) {
    return (
      <Sheet
        title="Chave criada"
        subtitle="ela aparece uma vez só — copie agora"
        onClose={onClose}
        footer={
          <button className="btn btn-primary" style={{ minHeight: 50 }} onClick={onClose}>
            Guardei
          </button>
        }
      >
        <div className="px-5 pb-4 grid gap-3">
          <div
            className="num"
            style={{
              background: "var(--card-2)",
              borderRadius: 14,
              padding: "14px 16px",
              wordBreak: "break-all",
              fontSize: 13.5,
              fontWeight: 700,
              lineHeight: 1.5,
            }}
          >
            {criada.key}
          </div>
          <button
            className="btn"
            style={{ minHeight: 44 }}
            onClick={() => {
              navigator.clipboard?.writeText(criada.key!).then(
                () => setCopiada(true),
                () => setCopiada(false),
              );
            }}
          >
            {copiada ? (
              <>
                <IconCheck size={17} /> copiada
              </>
            ) : (
              "Copiar"
            )}
          </button>
          <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13 }}>
            Guarde no cofre do seu agente, nunca no código. O servidor só tem o resumo dela: se
            perder, não dá para recuperar — cria outra e revoga esta.
          </p>
        </div>
      </Sheet>
    );
  }

  return (
    <Sheet
      title="Conectar um agente"
      subtitle="o que ele vai poder fazer por você"
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={!nome.trim() || escopos.length === 0 || criar.isPending}
          onClick={() => criar.mutate()}
        >
          {criar.isPending ? "Criando…" : "Criar chave"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4">
        <label className="grid gap-1.5">
          <span className="fld-label">Nome</span>
          <input className="field" value={nome} onChange={(e) => setNome(e.target.value)} />
        </label>

        <div className="grid gap-2">
          <span className="fld-label">O que ele pode fazer</span>
          {ESCOPOS.map((e) => {
            const on = escopos.includes(e.valor);
            return (
              <button
                key={e.valor}
                className="w-full text-left food-row"
                style={{ alignItems: "center", gridTemplateColumns: "28px 1fr" }}
                aria-pressed={on}
                onClick={() =>
                  setEscopos((l) => (on ? l.filter((x) => x !== e.valor) : [...l, e.valor]))
                }
              >
                <span
                  aria-hidden="true"
                  style={{
                    width: 24,
                    height: 24,
                    borderRadius: 999,
                    display: "grid",
                    placeItems: "center",
                    background: on ? "var(--brand)" : "transparent",
                    color: "var(--brand-ink)",
                    border: on ? "none" : "2px solid var(--line-strong)",
                  }}
                >
                  {on && <IconCheck size={15} />}
                </span>
                <span>
                  <span className="food-name block">{e.nome}</span>
                  <span className="food-sub">{e.explica}</span>
                </span>
              </button>
            );
          })}
        </div>

        <p style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 12.5 }}>
          Nenhum escopo dá poder de mudar a sua meta — isso é seu, e continua sendo.
        </p>

        {criar.isError && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
            {(criar.error as Error).message}
          </p>
        )}
      </div>
    </Sheet>
  );
}

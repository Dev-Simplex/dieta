/** Preparo e compras: o domingo antes da semana.
 *
 *  Duas listas que vêm do mesmo lugar — a semana-padrão. Uma diz quanto cozinhar
 *  (e quanto comprar cru, que não é o mesmo peso); a outra é o que levar na feira,
 *  com check e preço.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post } from "../lib/api";
import type { PrepPlan } from "../lib/types";
import { dayMonth, grams as fmtGrams, kcal as fmtKcal } from "../lib/format";
import { Sheet } from "./Sheet";
import { Segmented } from "./Segmented";
import { IconCheck, IconMinus, IconPlus } from "../lib/icons";

const GUARDA: Record<string, string> = { fridge: "geladeira", freezer: "congelador", pantry: "despensa" };

export function PreparoSheet({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [aba, setAba] = useState<"preparo" | "compras">("preparo");
  const [novo, setNovo] = useState("");

  const plano = useQuery({ queryKey: ["prep-current"], queryFn: () => get<PrepPlan | null>("/prep/current") });
  const recarrega = () => qc.invalidateQueries({ queryKey: ["prep-current"] });

  const gerar = useMutation({
    mutationFn: () => post<PrepPlan>("/prep", { days: 7 }),
    onSuccess: (p) => {
      qc.setQueryData(["prep-current"], p);
    },
  });
  const marcar = useMutation({
    mutationFn: ({ id, done }: { id: string; done: boolean }) => patch(`/prep/items/${id}`, { done }),
    onSuccess: recarrega,
  });
  const guardar = useMutation({
    mutationFn: ({ id, storage }: { id: string; storage: string }) => patch(`/prep/items/${id}`, { storage }),
    onSuccess: recarrega,
  });
  const comprar = useMutation({
    mutationFn: ({ id, checked }: { id: string; checked: boolean }) =>
      patch(`/prep/shopping/${id}`, { checked }),
    onSuccess: recarrega,
  });
  const incluir = useMutation({
    mutationFn: (texto: string) => post(`/prep/${plano.data!.id}/shopping`, { free_text: texto }),
    onSuccess: () => {
      setNovo("");
      recarrega();
    },
  });
  const tirar = useMutation({
    mutationFn: (id: string) => del(`/prep/shopping/${id}`),
    onSuccess: recarrega,
  });

  const p = plano.data;

  return (
    <Sheet
      title="Preparo e compras"
      subtitle={p ? `semana de ${dayMonth(p.week_start)}` : "a semana antes de ela começar"}
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={gerar.isPending}
          onClick={() => gerar.mutate()}
        >
          {gerar.isPending ? "Gerando…" : p ? "Gerar de novo" : "Gerar da semana-padrão"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-3 overflow-y-auto">
        {plano.isPending ? (
          <div className="skeleton" style={{ height: 80 }} />
        ) : !p ? (
          <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
            Ainda não há lista desta semana. Gerar soma o que os seus dias-modelo pedem, dia a dia, e devolve
            quanto cozinhar de cada coisa — e quanto comprar cru, que não é o mesmo peso.
          </p>
        ) : (
          <>
            <Segmented
              label="Lista"
              value={aba}
              onChange={setAba}
              options={[
                { value: "preparo", label: `Cozinhar (${p.items.filter((i) => !i.done).length})` },
                { value: "compras", label: `Feira (${p.shopping.filter((i) => !i.checked).length})` },
              ]}
            />

            {aba === "preparo" ? (
              <div>
                {p.items.map((i) => (
                  <div key={i.id} className="food-row" style={{ alignItems: "center", gridTemplateColumns: "36px 1fr auto" }}>
                    <button
                      aria-label={i.done ? `desfazer ${i.name}` : `marcar ${i.name} como pronto`}
                      onClick={() => marcar.mutate({ id: i.id, done: !i.done })}
                      style={marca(i.done)}
                    >
                      {i.done ? <IconCheck size={17} /> : null}
                    </button>
                    <span className="min-w-0">
                      <span className={`food-name block truncate${i.done ? " is-skipped" : ""}`}>{i.name}</span>
                      <button
                        className="food-sub"
                        style={{ textDecoration: "underline", textUnderlineOffset: 2 }}
                        onClick={() =>
                          guardar.mutate({
                            id: i.id,
                            storage: i.storage === "fridge" ? "freezer" : i.storage === "freezer" ? "pantry" : "fridge",
                          })
                        }
                      >
                        {GUARDA[i.storage]}
                      </button>
                    </span>
                    <span style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <span className="num food-kcal block">{fmtGrams(i.grams_cooked)} g</span>
                      <span className="num food-sub">
                        {i.yield_known ? `${fmtGrams(i.grams_raw)} g crus` : "cru = cozido"}
                      </span>
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div>
                {p.shopping.map((i) => (
                  <div key={i.id} className="food-row" style={{ alignItems: "center", gridTemplateColumns: "36px 1fr auto" }}>
                    <button
                      aria-label={i.checked ? `desmarcar ${i.name}` : `marcar ${i.name} como comprado`}
                      onClick={() => comprar.mutate({ id: i.id, checked: !i.checked })}
                      style={marca(i.checked)}
                    >
                      {i.checked ? <IconCheck size={17} /> : null}
                    </button>
                    <span className="min-w-0">
                      <span className={`food-name block truncate${i.checked ? " is-skipped" : ""}`}>{i.name}</span>
                      {i.quantity != null && (
                        <span className="food-sub num">
                          {fmtGrams(i.quantity)} {i.unit ?? ""}
                        </span>
                      )}
                    </span>
                    <button
                      className="btn btn-ghost btn-sm btn-pill"
                      aria-label={`tirar ${i.name}`}
                      onClick={() => tirar.mutate(i.id)}
                    >
                      <IconMinus size={16} />
                    </button>
                  </div>
                ))}

                <div className="grid gap-2 pt-3" style={{ gridTemplateColumns: "1fr auto" }}>
                  <input
                    className="field"
                    placeholder="café, sabão, o que falta…"
                    value={novo}
                    onChange={(e) => setNovo(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && novo.trim() && incluir.mutate(novo.trim())}
                  />
                  <button
                    className="btn"
                    disabled={!novo.trim() || incluir.isPending}
                    onClick={() => incluir.mutate(novo.trim())}
                  >
                    <IconPlus size={17} />
                  </button>
                </div>

                {p.total_price > 0 && (
                  <div className="flex items-baseline justify-between pt-3">
                    <span style={{ fontWeight: 700, color: "var(--ink-2)" }}>Preço lançado</span>
                    <span className="num" style={{ fontWeight: 800 }}>
                      R$ {fmtKcal(p.total_price)}
                    </span>
                  </div>
                )}
              </div>
            )}
          </>
        )}

        {gerar.isError && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600, fontSize: 13.5 }}>
            {(gerar.error as Error).message}
          </p>
        )}
      </div>
    </Sheet>
  );
}

const marca = (feito: boolean) =>
  ({
    width: 28,
    height: 28,
    borderRadius: 999,
    display: "grid",
    placeItems: "center",
    background: feito ? "var(--brand)" : "transparent",
    color: feito ? "var(--brand-ink)" : "var(--ink-3)",
    border: feito ? "none" : "2px solid var(--line-strong)",
  }) as const;

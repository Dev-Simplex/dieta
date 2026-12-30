/** Treino: a sessão ao vivo é a tela; rotinas e recordes são o que sobra em volta.
 *
 *  Na academia, entre séries, a pergunta é uma só — "quanto eu fiz da última vez?".
 *  Por isso o anterior vem na mesma linha da série de hoje, e marcar a série feita
 *  é um toque no círculo, como "comi" na tela Hoje.
 */
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post } from "../lib/api";
import type {
  Exercise,
  ProgressionKind,
  Routine,
  TrainingCalendarMonth,
  TrainingFrequency,
  TrainingSchedule,
  TrainingSummary,
  Workout,
  WorkoutExercise,
  WorkoutSet,
} from "../lib/types";
import { dayMonth, grams as fmtNum, kcal as fmtKcal } from "../lib/format";
import { ScreenHeader } from "../components/ScreenHeader";
import { TrainingCalendar } from "../components/TrainingCalendar";
import { MapaMuscular } from "../components/MapaMuscular";
import { Sheet } from "../components/Sheet";
import { CampoNumero } from "../components/CampoNumero";
import { PainelDescanso } from "../components/Descanso";
import { Segmented } from "../components/Segmented";
import { Movimento } from "../components/Movimento";
import { temDesenho } from "../lib/movimento";
import { DESCANSO_PADRAO_S, useDescanso } from "../lib/descanso";
import { IconCheck, IconMinus, IconPlus, IconPlusCircle, IconUndo } from "../lib/icons";

export default function Training() {
  const qc = useQueryClient();
  const [rotinas, setRotinas] = useState(false);
  const [editando, setEditando] = useState<Routine | { nova: true } | null>(null);
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setActionSlot(document.getElementById("action-slot")), []);

  const resumo = useQuery({ queryKey: ["training-summary"], queryFn: () => get<TrainingSummary>("/training/summary") });
  const lista = useQuery({ queryKey: ["routines"], queryFn: () => get<Routine[]>("/training/routines") });
  const sessoes = useQuery({ queryKey: ["workouts"], queryFn: () => get<Workout[]>("/training/workouts?n=10") });

  const abertaId = resumo.data?.open_workout?.id ?? null;
  const aberta = useQuery({
    queryKey: ["workout", abertaId],
    queryFn: () => get<Workout>(`/training/workouts/${abertaId}`),
    enabled: !!abertaId,
  });

  const recarrega = () => {
    for (const k of ["training-summary", "workouts", "workout", "routines", "training-calendar", "training-calendar-frequency", "training-muscle-map"]) {
      qc.invalidateQueries({ queryKey: [k] });
    }
  };

  const descanso = useDescanso(abertaId);
  // o tempo é o do exercício na rotina da sessão; sessão livre ou alvo vazio fica no padrão,
  // e alvo zero quer dizer "sem descanso"
  const segundosDeDescanso = (exerciseId: string) => {
    const rotina = lista.data?.find((r) => r.id === aberta.data?.routine_id);
    const alvo = rotina?.exercises.find((e) => e.exercise_id === exerciseId)?.target_rest_s;
    return alvo ?? DESCANSO_PADRAO_S;
  };
  const emSessao = !!aberta.data && !aberta.data.ended_at;
  const primeiroExercicioPendente = aberta.data?.exercises.find((e) => e.sets.some((s) => !s.done))?.exercise_id;
  const primeiraVez = sessoes.isSuccess && sessoes.data.length === 0 && resumo.isSuccess && !abertaId;
  const mostrandoInicio = primeiraVez && lista.isSuccess;
  const verificandoInicio = sessoes.isPending ||
    (sessoes.isSuccess && sessoes.data.length === 0 &&
      (resumo.isPending || (primeiraVez && lista.isPending)));
  const diasTreino = useQuery({
    queryKey: ["training-calendar-schedule"],
    queryFn: () => get<TrainingSchedule>("/training/calendar/schedule"),
    enabled: mostrandoInicio,
  });
  const calendario = useQuery({
    queryKey: ["training-calendar", undefined, undefined],
    queryFn: () => get<TrainingCalendarMonth>("/training/calendar"),
    enabled: mostrandoInicio,
  });
  const frequencia = useQuery({
    queryKey: ["training-calendar-frequency"],
    queryFn: () => get<TrainingFrequency>("/training/calendar/summary"),
    enabled: mostrandoInicio,
  });
  const mostrarCalendario = !mostrandoInicio || !!diasTreino.data?.effective_from ||
    !!diasTreino.data?.weekdays.length || !!frequencia.data?.year.visits ||
    !!calendario.data?.days.some((day) => day.manual || day.overridden) ||
    diasTreino.isError || calendario.isError || frequencia.isError;

  const comecar = useMutation({
    mutationFn: (routine_id: string | null) => post<Workout>("/training/workouts", { routine_id }),
    onSuccess: () => {
      recarrega();
      setRotinas(false);
    },
  });

  return (
    <>
      <ScreenHeader title="Treino" sub={aberta.data && !aberta.data.ended_at ? "sessão em andamento" : "rotinas, sessão e recordes"} />

      {/* com o painel de descanso no encaixe, o fim da lista ganha a altura dele (pb-60 = pb-36 + ~96 px) */}
      <main
        className={`mx-auto px-4 ${emSessao && descanso.ativo ? "pb-60" : "pb-36"}`}
        style={{ maxWidth: 560, marginTop: -14 }}
      >
        {aberta.data && !aberta.data.ended_at ? (
          <>
            <SessaoAoVivo
              sessao={aberta.data}
              primeiroExercicioPendente={primeiroExercicioPendente}
              onMudou={recarrega}
              onSerieFeita={(setId, exerciseId) => descanso.iniciar(setId, segundosDeDescanso(exerciseId))}
              onSerieDesfeita={descanso.cancelarDa}
            />
            <TrainingCalendar />
          </>
        ) : verificandoInicio ? (
          <section className="card card-pad enter" aria-label="carregando treino">
            <div className="skeleton" style={{ height: 110 }} />
          </section>
        ) : (
          <>
            {!mostrandoInicio && <section className="card card-pad enter" aria-label="esta semana">
              <h2 style={{ fontSize: 17, fontWeight: 800 }}>Esta semana</h2>
              {resumo.isPending ? (
                <div className="skeleton mt-2" style={{ height: 56 }} />
              ) : (
                <>
                  <div className="grid gap-2 pt-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
                    <Bloco titulo="Volume" valor={`${fmtKcal(resumo.data?.week_volume_kg ?? 0)} kg`} />
                    <Bloco titulo="Sessões" valor={String(resumo.data?.week_workouts ?? 0)} />
                  </div>
                  {resumo.data && Object.keys(resumo.data.week_volume_by_muscle).length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-3">
                      {Object.entries(resumo.data.week_volume_by_muscle)
                        .sort((a, b) => b[1] - a[1])
                        .map(([musculo, kg]) => (
                          <span key={musculo} className="pill">
                            {musculo} <span className="num">{fmtKcal(kg)} kg</span>
                          </span>
                        ))}
                    </div>
                  )}
                </>
              )}
            </section>}

            {mostrandoInicio && lista.data.length === 0 ? (
              <section className="card card-pad enter" aria-label="seu primeiro treino">
                <h2 style={{ fontSize: 17, fontWeight: 800 }}>Seu primeiro treino</h2>
                <p className="pt-2" style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
                  Crie uma rotina para deixar exercícios, séries e repetições prontos. Para começar sem rotina,
                  toque em Começar treino no rodapé.
                </p>
                <button className="btn btn-brand-ghost mt-3" style={{ minHeight: 44 }}
                  onClick={() => setEditando({ nova: true })}>
                  Criar rotina
                </button>
              </section>
            ) : <section className={`card ${mostrandoInicio ? "" : "mt-4 "}enter`} aria-label="rotinas">
              <div className="card-pad flex items-baseline justify-between" style={{ paddingBottom: 8 }}>
                <h2 style={{ fontSize: 17, fontWeight: 800 }}>Rotinas</h2>
                <button className="btn btn-brand-ghost btn-sm" onClick={() => setEditando({ nova: true })}>
                  + rotina
                </button>
              </div>
              {lista.isPending ? (
                <div className="px-4 pb-4">
                  <div className="skeleton" style={{ height: 48 }} />
                </div>
              ) : lista.data && lista.data.length > 0 ? (
                <div className="px-4">
                  {lista.data.map((r) => (
                    <div key={r.id} className="food-row" style={{ alignItems: "center" }}>
                      <button className="min-w-0 text-left" onClick={() => setEditando(r)}>
                        <span className="food-name block">{r.name}</span>
                        <span className="food-sub">
                          {r.exercises.length} {r.exercises.length === 1 ? "exercício" : "exercícios"}
                          {r.exercises.length > 0 ? ` · ${r.exercises.map((e) => e.name).slice(0, 2).join(", ")}…` : ""}
                        </span>
                        {r.exercises.some((e) => e.progression_type !== "none") && (
                          <span className="flex flex-wrap gap-1.5" style={{ marginTop: 4 }}>
                            {[...new Set(r.exercises.map((e) => e.progression_type))]
                              .filter((k) => k !== "none")
                              .map((k) => (
                                <span key={k} className="pill pill-brand">
                                  {rotuloProgressao(k)}
                                </span>
                              ))}
                          </span>
                        )}
                      </button>
                      <button
                        className="btn btn-sm"
                        disabled={comecar.isPending}
                        onClick={() => comecar.mutate(r.id)}
                      >
                        Começar
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="px-4 pb-4" style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
                  Nenhuma rotina ainda. Uma rotina é a lista de exercícios do dia — treino A, B, C — com séries
                  e repetições de alvo. A sessão nasce dela já montada.
                </p>
              )}
            </section>}

            {mostrarCalendario && <TrainingCalendar />}

            {!mostrandoInicio && <MapaMuscular />}

            {resumo.data && resumo.data.records.length > 0 && (
              <section className="card mt-4 enter" aria-label="recordes">
                <div className="card-pad flex items-baseline justify-between" style={{ paddingBottom: 4 }}>
                  <h2 style={{ fontSize: 17, fontWeight: 800 }}>Recordes</h2>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}>1RM estimado</span>
                </div>
                <div className="px-4">
                  {resumo.data.records.map((r) => (
                    <div key={r.exercise_id} className="food-row" style={{ alignItems: "center" }}>
                      <span className="min-w-0">
                        <span className="food-name block truncate">{r.name}</span>
                        <span className="food-sub num">
                          {r.reps} × {fmtNum(r.load_kg, 1)} kg
                        </span>
                      </span>
                      <span className="num food-kcal">{fmtNum(r.one_rm_kg, 1)} kg</span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {sessoes.data && sessoes.data.length > 0 && (
              <section className="card mt-4 enter" aria-label="últimas sessões">
                <div className="card-pad" style={{ paddingBottom: 4 }}>
                  <h2 style={{ fontSize: 17, fontWeight: 800 }}>Últimas sessões</h2>
                </div>
                <div className="px-4">
                  {sessoes.data.map((w) => (
                    <div key={w.id} className="food-row" style={{ alignItems: "center" }}>
                      <span className="min-w-0">
                        <span className="food-name block truncate">{w.routine_name ?? "Sessão livre"}</span>
                        <span className="food-sub">
                          <span className="num">{dayMonth(w.date)}</span> · {w.sets_done} séries
                          {!w.ended_at ? " · em andamento" : ""}
                        </span>
                      </span>
                      <span className="num food-kcal">{fmtKcal(w.volume_kg)} kg</span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <p className="pt-4" style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13 }}>
              Caloria gasta no treino não entra na meta do dia: a meta é a que você definiu, e o treino é
              medido pelo que ele é — carga, repetição e volume.
            </p>
          </>
        )}
      </main>

      {actionSlot &&
        createPortal(
          resumo.isPending || (!!abertaId && aberta.isPending) ? (
            <div className="skeleton" style={{ height: 48 }} aria-hidden="true" />
          ) : aberta.data && !aberta.data.ended_at ? (
            <div className="grid gap-2">
              <PainelDescanso d={descanso} />
              <TerminarBotao
                sessao={aberta.data}
                temPendente={!!primeiroExercicioPendente}
                onPronto={() => {
                  descanso.fechar();
                  recarrega();
                }}
              />
            </div>
          ) : (
            <button
              className="btn btn-primary"
              style={{ minHeight: 48 }}
              disabled={comecar.isPending}
              onClick={() => (lista.data && lista.data.length > 0 ? setRotinas(true) : comecar.mutate(null))}
            >
              <IconPlusCircle size={20} /> Começar treino
            </button>
          ),
          actionSlot,
        )}

      {rotinas && lista.data && (
        <Sheet title="Começar treino" subtitle="de qual rotina?" onClose={() => setRotinas(false)}>
          <div className="px-5 pb-6 grid gap-2">
            {lista.data.map((r) => (
              <button key={r.id} className="btn" style={{ minHeight: 48 }} onClick={() => comecar.mutate(r.id)}>
                {r.name}
              </button>
            ))}
            <button className="btn btn-ghost" style={{ minHeight: 48 }} onClick={() => comecar.mutate(null)}>
              Sessão livre, sem rotina
            </button>
          </div>
        </Sheet>
      )}

      {editando && (
        <RotinaSheet
          base={"nova" in editando ? null : editando}
          onClose={() => setEditando(null)}
          onPronto={() => {
            recarrega();
            setEditando(null);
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

function sessaoSemSeries(sessao: Workout) {
  return sessao.exercises.every((e) => e.sets.length === 0);
}

function TerminarBotao({ sessao, temPendente, onPronto }: {
  sessao: Workout; temPendente: boolean; onPronto: () => void;
}) {
  const terminar = useMutation({
    mutationFn: () => patch(`/training/workouts/${sessao.id}`, { ended: true }),
    onSuccess: onPronto,
  });
  return (
    <button
      className={temPendente || sessaoSemSeries(sessao) ? "btn" : "btn btn-primary"}
      style={{ minHeight: 48 }}
      disabled={terminar.isPending}
      onClick={() => terminar.mutate()}
    >
      <IconCheck size={20} /> Terminar treino
    </button>
  );
}

/** O que a série avisa ao ser marcada ou desmarcada: é daí que nasce o descanso. */
type AvisosDeSerie = {
  onSerieFeita: (setId: string, exerciseId: string) => void;
  onSerieDesfeita: (setId: string) => void;
};

/** A sessão em andamento: um cartão por exercício, a série de hoje e a da última vez. */
function SessaoAoVivo({
  sessao,
  primeiroExercicioPendente,
  onMudou,
  onSerieFeita,
  onSerieDesfeita,
}: { sessao: Workout; primeiroExercicioPendente?: string; onMudou: () => void } & AvisosDeSerie) {
  const [incluir, setIncluir] = useState(false);
  const vazia = sessaoSemSeries(sessao);

  return (
    <>
      <section className="card card-pad enter" aria-label="resumo da sessão">
        <div className="flex items-end justify-between gap-3">
          <div>
            <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ink-2)" }}>Volume até agora</div>
            <div className="flex items-baseline gap-1.5" style={{ paddingTop: 2 }}>
              <span className="num" style={{ fontSize: 38, fontWeight: 800, lineHeight: 1, letterSpacing: "-0.02em" }}>
                {fmtKcal(sessao.volume_kg)}
              </span>
              <span style={{ fontSize: 15, fontWeight: 700, color: "var(--ink-2)" }}>kg</span>
            </div>
          </div>
          <span className="pill pill-brand">
            {sessao.sets_done} {sessao.sets_done === 1 ? "série feita" : "séries feitas"}
          </span>
        </div>
      </section>

      {sessao.exercises.map((e) => (
        <ExercicioCard
          key={e.exercise_id}
          workoutId={sessao.id}
          bloco={e}
          concluirPrimaria={e.exercise_id === primeiroExercicioPendente}
          onMudou={onMudou}
          onSerieFeita={onSerieFeita}
          onSerieDesfeita={onSerieDesfeita}
        />
      ))}

      <button className={vazia ? "btn btn-primary mt-4" : "btn mt-4"}
        style={{ width: "100%", minHeight: 48 }} onClick={() => setIncluir(true)}>
        <IconPlus size={18} /> {vazia ? "Adicionar exercício" : "Outro exercício"}
      </button>

      {incluir && (
        <EscolherExercicio
          onClose={() => setIncluir(false)}
          onEscolher={(ex) => {
            post(`/training/workouts/${sessao.id}/sets`, { exercise_id: ex.id, done: false }).then(() => {
              onMudou();
              setIncluir(false);
            });
          }}
        />
      )}
    </>
  );
}

function ExercicioCard({
  workoutId,
  bloco,
  concluirPrimaria,
  onMudou,
  onSerieFeita,
  onSerieDesfeita,
}: {
  workoutId: string;
  bloco: WorkoutExercise;
  concluirPrimaria: boolean;
  onMudou: () => void;
} & AvisosDeSerie) {
  // série nova nasce com o que a última tinha: na academia se repete a carga e se
  // muda uma coisa de cada vez
  const ultima = bloco.sets[bloco.sets.length - 1];
  const feitas = bloco.sets.filter((s) => s.done).length;
  const total = bloco.sets.length;
  const concluido = total > 0 && feitas === total;
  const primeiraPendente = bloco.sets.find((s) => !s.done)?.id;
  const proximaSerie = bloco.sets.reduce((maior, s) => Math.max(maior, s.set_no), 0) + 1;
  const [anunciarProgresso, setAnunciarProgresso] = useState(false);
  const [removidaId, setRemovidaId] = useState<string | null>(null);
  const [marcandoId, setMarcandoId] = useState<string | null>(null);
  const ultimoToqueGuiado = useRef(0);
  const ultimoSalvamento = useRef<{ id: string; promise: Promise<Workout> } | null>(null);
  const permitirMarcacao = (guiada: boolean) => {
    const agora = Date.now();
    if (agora - ultimoToqueGuiado.current < 500) return false;
    if (guiada) ultimoToqueGuiado.current = agora;
    return true;
  };
  const atualizar = () => {
    setAnunciarProgresso(true);
    onMudou();
  };
  const incluir = useMutation({
    mutationFn: () =>
      post(`/training/workouts/${workoutId}/sets`, {
        exercise_id: bloco.exercise_id,
        reps: ultima?.reps ?? null,
        load_kg: ultima?.load_kg ?? null,
        done: false,
      }),
    onSuccess: atualizar,
  });
  const remover = useMutation({
    mutationFn: async (setId: string) => {
      if (ultimoSalvamento.current?.id === setId) {
        const salvo = await ultimoSalvamento.current.promise.catch(() => null);
        if (salvo?.exercises.some((ex) => ex.sets.some((s) => s.id === setId && s.done))) return false;
      }
      await del(`/training/sets/${setId}`);
      return true;
    },
    onSuccess: (apagou, setId) => {
      if (apagou) setRemovidaId(setId);
      atualizar();
    },
  });

  return (
    <section className="card mt-4 enter movimento-alvo" aria-label={bloco.name}>
      <div className="card-pad" style={{ paddingBottom: 6 }}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 style={{ fontSize: 17, fontWeight: 800 }}>{bloco.name}</h2>
            <p className="food-sub" style={{ paddingTop: 2 }}>
              {bloco.previous ? (
                <>
                  última vez em <span className="num">{dayMonth(bloco.previous.date)}</span>:{" "}
                  <span className="num">
                    {bloco.previous.sets
                      .filter((s) => s.done)
                      .map((s) => `${s.reps ?? "—"}×${fmtNum(s.load_kg, 1)}`)
                      .join(" · ") || "—"}
                  </span>
                </>
              ) : (
                "primeira vez com este exercício"
              )}
            </p>
          </div>
          <Movimento externalId={bloco.external_id} tamanho={72} />
        </div>
        {bloco.progression && bloco.progression.kind !== "none" && (
          <div className="mt-2" style={{ background: "var(--brand-wash)", borderRadius: 12, padding: "8px 11px" }}>
            <div className="flex items-baseline justify-between gap-2">
              <span style={{ fontSize: 11.5, fontWeight: 800, color: "var(--brand-strong)" }}>
                META DE HOJE · {rotuloProgressao(bloco.progression.kind).toUpperCase()}
              </span>
              <span className="num" style={{ fontSize: 15, fontWeight: 800 }}>
                {bloco.progression.sets}×{bloco.progression.reps}
                {bloco.progression.load_kg != null ? ` · ${fmtNum(bloco.progression.load_kg, 1)} kg` : ""}
              </span>
            </div>
            <p style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink-2)", paddingTop: 2 }}>
              {bloco.progression.reason}
            </p>
          </div>
        )}
        <div className="mt-3">
          <div className="flex items-start gap-1.5"
            style={{ fontSize: 13.5, fontWeight: 700, color: concluido ? "var(--ok)" : "var(--ink-2)" }}
            aria-live={anunciarProgresso ? "polite" : "off"} aria-atomic="true">
            {concluido && <span aria-hidden="true"><IconCheck size={17} /></span>}
            <span className="min-w-0">
              {concluido && "Exercício concluído · "}
              <span className="num">{feitas} de {total}</span>{" "}
              {total === 1 ? "série concluída" : "séries concluídas"}
            </span>
          </div>
          <div className="meter mt-2" aria-hidden="true">
            <i style={{ transform: `scaleX(${total > 0 ? feitas / total : 0})`,
              background: concluido ? "var(--ok)" : "var(--brand)" }} />
          </div>
        </div>
      </div>

      <div className="px-4">
        {bloco.sets.map((s, i) => (
          <SerieLinha
            key={s.id}
            serie={s}
            anterior={bloco.previous?.sets[i] ?? null}
            primeiraPendente={s.id === primeiraPendente}
            concluirPrimaria={concluirPrimaria && s.id === primeiraPendente}
            permitirMarcacao={permitirMarcacao}
            removendo={remover.isPending && s.id === ultima?.id}
            onSalvarPendente={s.id === ultima?.id ? (promise) => {
              ultimoSalvamento.current = { id: s.id, promise };
            } : undefined}
            onMarcando={s.id === ultima?.id ? (pending) => setMarcandoId((current) =>
              pending ? s.id : current === s.id ? null : current) : undefined}
            onMudou={atualizar}
            onFeita={() => onSerieFeita(s.id, bloco.exercise_id)}
            onDesfeita={() => onSerieDesfeita(s.id)}
          />
        ))}
      </div>

      <div className="px-4 pb-4 pt-2">
        {concluido ? (
          <button className="btn" style={acaoSerieStyle} disabled={incluir.isPending || remover.isPending || removidaId === ultima?.id}
            onClick={() => { if (permitirMarcacao(true)) incluir.mutate(); }}>
            <IconPlus size={18} /> Fazer série <span className="num">{proximaSerie}</span>
          </button>
        ) : (
          <div className="flex items-center gap-2">
            <button className="btn btn-sm"
              style={acaoRodapeSerieStyle}
              disabled={incluir.isPending || remover.isPending || removidaId === ultima?.id}
              onClick={() => { if (permitirMarcacao(true)) incluir.mutate(); }}>
              <IconPlus size={16} /> série
            </button>
            {ultima && !ultima.done && (
              <button className="btn btn-danger btn-sm"
                style={{ ...acaoRodapeSerieStyle, background: "var(--card-2)" }}
                disabled={incluir.isPending || remover.isPending || marcandoId === ultima.id || removidaId === ultima.id}
                onClick={() => { if (permitirMarcacao(true)) remover.mutate(ultima.id); }}>
                <IconMinus size={15} />
                {total === 1 ? "Remover exercício" : <>Remover série <span className="num">{ultima.set_no}</span></>}
              </button>
            )}
          </div>
        )}
        {remover.isError && (
          <p className="pt-2" role="alert" style={{ color: "var(--over)", fontSize: 13.5, fontWeight: 600 }}>
            Não foi possível remover. Tente de novo.
          </p>
        )}
      </div>
    </section>
  );
}

const ROTULO_RECORDE = { load: "carga", one_rm: "1RM", volume: "volume" } as const;
const EXTENSO_RECORDE = { load: "carga", one_rm: "1RM estimado", volume: "volume" } as const;
const acaoSerieStyle = { width: "100%", minHeight: 48, background: "var(--brand-wash)", color: "var(--brand-on-card)" };
const acaoRodapeSerieStyle = { flex: "1 1 0", minWidth: 0, minHeight: 44, padding: "0 5px", gap: 4, fontSize: 12.5, whiteSpace: "nowrap" as const };

function SerieLinha({
  serie,
  anterior,
  primeiraPendente,
  concluirPrimaria,
  permitirMarcacao,
  removendo,
  onSalvarPendente,
  onMarcando,
  onMudou,
  onFeita,
  onDesfeita,
}: {
  serie: WorkoutSet;
  anterior: WorkoutSet | null;
  primeiraPendente: boolean;
  concluirPrimaria: boolean;
  permitirMarcacao: (guiada: boolean) => boolean;
  removendo: boolean;
  onSalvarPendente?: (promise: Promise<Workout>) => void;
  onMarcando?: (pending: boolean) => void;
  onMudou: () => void;
  onFeita: () => void;
  onDesfeita: () => void;
}) {
  const [reps, setReps] = useState(serie.reps ?? 0);
  const [carga, setCarga] = useState(serie.load_kg ?? 0);
  const [marcandoPendente, setMarcandoPendente] = useState(false);
  const acaoPressionada = useRef(false);
  const marcando = useRef(false);
  const filaDeSalvamento = useRef<Promise<unknown>>(Promise.resolve());
  const valoresServidor = useRef({ reps: serie.reps ?? 0, carga: serie.load_kg ?? 0 });
  const ultimoEnvio = useRef<{ reps: number; carga: number } | null>(null);
  useEffect(() => {
    const anterior = valoresServidor.current;
    const atual = { reps: serie.reps ?? 0, carga: serie.load_kg ?? 0 };
    setReps((valor) => valor === anterior.reps ? atual.reps : valor);
    setCarga((valor) => valor === anterior.carga ? atual.carga : valor);
    valoresServidor.current = atual;
    if (ultimoEnvio.current?.reps === atual.reps && ultimoEnvio.current.carga === atual.carga) {
      ultimoEnvio.current = null;
    }
  }, [serie.reps, serie.load_kg]);

  const salvar = useMutation({
    mutationFn: (dados: Record<string, unknown>) => patch<Workout>(`/training/sets/${serie.id}`, dados),
    onSuccess: onMudou,
  });
  const guardar = (dados: Record<string, unknown>) => {
    const anterior = ultimoEnvio.current ?? valoresServidor.current;
    const enviado = {
      reps: typeof dados.reps === "number" ? dados.reps : anterior.reps,
      carga: typeof dados.load_kg === "number" ? dados.load_kg : anterior.carga,
    };
    ultimoEnvio.current = enviado;
    const proximo = filaDeSalvamento.current.catch(() => undefined).then(() => salvar.mutateAsync(dados));
    filaDeSalvamento.current = proximo;
    onSalvarPendente?.(proximo);
    return proximo.catch((error) => {
      if (ultimoEnvio.current === enviado) ultimoEnvio.current = null;
      throw error;
    });
  };

  const recordes = serie.records ?? [];
  // o descanso começa no toque, não na resposta do servidor: com sinal ruim na academia, esperar
  // a resposta comeria segundos do descanso; se o servidor recusar, o descanso é desfeito
  const marcar = (guiada: boolean) => {
    acaoPressionada.current = false;
    if (marcando.current || !permitirMarcacao(guiada)) return;
    marcando.current = true;
    setMarcandoPendente(true);
    onMarcando?.(true);
    const feita = !serie.done;
    if (feita) onFeita();
    else onDesfeita();
    void guardar({ done: feita, reps, load_kg: carga })
      .catch(() => { if (feita) onDesfeita(); })
      .finally(() => {
        marcando.current = false;
        setMarcandoPendente(false);
        onMarcando?.(false);
      });
  };

  return (
    <div
      className="grid items-center gap-2 py-2"
      style={{ gridTemplateColumns: primeiraPendente ? "26px minmax(0, 1fr) minmax(0, 1fr)" :
        "26px minmax(0, 1fr) minmax(0, 1fr) 44px", borderTop: "1px solid var(--line)" }}
      onBlurCapture={(e) => {
        if (acaoPressionada.current || marcando.current || removendo || e.currentTarget.contains(e.relatedTarget)) return;
        const salvo = ultimoEnvio.current ?? valoresServidor.current;
        const dados: Record<string, unknown> = {};
        if (reps !== salvo.reps) dados.reps = reps;
        if (carga !== salvo.carga) dados.load_kg = carga;
        if (Object.keys(dados).length > 0) void guardar(dados).catch(() => undefined);
      }}
    >
      <span className="num" style={{ fontWeight: 800, color: serie.done ? "var(--ink)" : "var(--ink-3)" }}>
        {serie.set_no}
      </span>
      <label className="grid gap-0.5">
        <span style={{ fontSize: 10.5, fontWeight: 700, color: "var(--ink-3)" }}>
          reps {anterior?.reps != null && <span className="num">· {anterior.reps}</span>}
        </span>
        <CampoNumero
          className="field num"
          style={{ padding: "8px 10px" }}
          value={reps}
          onChange={setReps}
          disabled={removendo}
          aria-label={`repetições da série ${serie.set_no}`}
        />
      </label>
      <label className="grid gap-0.5">
        <span style={{ fontSize: 10.5, fontWeight: 700, color: "var(--ink-3)" }}>
          kg {anterior?.load_kg != null && <span className="num">· {fmtNum(anterior.load_kg, 1)}</span>}
        </span>
        <CampoNumero
          className="field num"
          style={{ padding: "8px 10px" }}
          value={carga}
          onChange={setCarga}
          disabled={removendo}
          aria-label={`carga da série ${serie.set_no}`}
        />
      </label>
      {primeiraPendente ? (
        <button className={concluirPrimaria ? "btn btn-primary" : "btn"}
          style={{ ...(concluirPrimaria ? { width: "100%", minHeight: 48 } : acaoSerieStyle), gridColumn: "1 / -1" }}
          disabled={marcandoPendente || removendo}
          onPointerDown={() => { acaoPressionada.current = true; }}
          onPointerCancel={() => { acaoPressionada.current = false; }}
          onPointerLeave={() => { acaoPressionada.current = false; }}
          onClick={() => marcar(true)}>
          <IconCheck size={19} /> Concluir série <span className="num">{serie.set_no}</span>
        </button>
      ) : (
        <button
          aria-label={serie.done ? `desfazer série ${serie.set_no}` : `marcar série ${serie.set_no} como feita`}
          disabled={marcandoPendente || removendo}
          onPointerDown={() => { acaoPressionada.current = true; }}
          onPointerCancel={() => { acaoPressionada.current = false; }}
          onPointerLeave={() => { acaoPressionada.current = false; }}
          onClick={() => marcar(false)}
          style={{
            width: 44,
            height: 44,
            borderRadius: 999,
            display: "grid",
            placeItems: "center",
            justifySelf: "end",
            background: serie.done ? "var(--brand)" : "transparent",
            color: serie.done ? "var(--brand-ink)" : "var(--ink-3)",
            border: serie.done ? "none" : "2px solid var(--line-strong)",
          }}
        >
          {serie.done ? <IconCheck size={19} /> : null}
        </button>
      )}
      {recordes.length > 0 && (
        <span
          role="img"
          className="pill pill-ok"
          style={{ gridColumn: "2 / -1", justifySelf: "start" }}
          aria-label={`Recorde de ${recordes.map((k) => EXTENSO_RECORDE[k]).join(", ")} na série ${serie.set_no}`}
        >
          Recorde · {recordes.map((k) => ROTULO_RECORDE[k]).join(" · ")}
        </span>
      )}
    </div>
  );
}

function EscolherExercicio({
  onClose,
  onEscolher,
}: {
  onClose: () => void;
  onEscolher: (e: Exercise) => void;
}) {
  const [q, setQ] = useState("");
  const lista = useQuery({
    queryKey: ["exercises", q],
    queryFn: () => get<Exercise[]>(`/training/exercises?q=${encodeURIComponent(q)}`),
  });

  return (
    <Sheet title="Exercício" subtitle="da base ou seu" onClose={onClose}>
      <div className="px-5">
        <input
          className="field"
          placeholder="supino, agachamento, rosca…"
          value={q}
          autoFocus
          onChange={(e) => setQ(e.target.value)}
          aria-label="Buscar exercício"
        />
      </div>
      <div className="overflow-y-auto px-5 pb-6" style={{ minHeight: 260 }}>
        {lista.data?.map((e) => (
          <button
            key={e.id}
            className="food-row w-full text-left"
            style={{ alignItems: "center" }}
            onClick={() => onEscolher(e)}
          >
            <span className="min-w-0">
              <span className="food-name block truncate">{e.name}</span>
              <span className="food-sub">
                {[e.muscle_group, e.equipment].filter(Boolean).join(" · ")}
              </span>
            </span>
            <Movimento externalId={e.external_id} />
          </button>
        ))}
        {lista.data?.some((e) => temDesenho(e.external_id)) && (
          <p className="food-sub" style={{ paddingTop: 12, textAlign: "center" }}>
            Desenhos: Everkinetic (Greg Priday) ·{" "}
            <a
              href="https://creativecommons.org/licenses/by-sa/4.0/deed.pt-br"
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--brand-on-card)", textDecoration: "underline" }}
            >
              CC BY-SA 4.0
            </a>
          </p>
        )}
      </div>
    </Sheet>
  );
}

type ItemRotina = {
  exercise_id: string;
  name: string;
  target_sets: number;
  target_reps: number;
  progression_type: ProgressionKind;
  rep_min: number;
  rep_max: number;
  set_min: number;
  set_max: number;
  load_step_kg: number;
};

const itemNovo: Omit<ItemRotina, "exercise_id" | "name"> = {
  target_sets: 3,
  target_reps: 10,
  progression_type: "none",
  rep_min: 8,
  rep_max: 12,
  set_min: 3,
  set_max: 5,
  load_step_kg: 2.5,
};

const faixa = (k: ProgressionKind) => k === "double" || k === "triple";

function rotuloProgressao(k: ProgressionKind) {
  return { none: "Fixa", linear: "Linear", double: "Dupla", triple: "Tripla" }[k];
}

function explicaProgressao(k: ProgressionKind) {
  return {
    none: "",
    linear: "Fechou todas as séries nas reps da meta? A carga sobe na próxima.",
    double: "Sobe uma repetição por vez até o fim da faixa; fechou a faixa, sobe a carga e volta ao começo.",
    triple: "Primeiro as repetições, depois mais uma série; fechou séries e reps no máximo, sobe a carga.",
  }[k];
}

function Campo({
  rotulo,
  valor,
  onChange,
  nome,
}: {
  rotulo: string;
  valor: number;
  onChange: (v: number) => void;
  nome: string;
}) {
  return (
    <label className="grid gap-0.5">
      <span style={{ fontSize: 10.5, fontWeight: 700, color: "var(--ink-3)" }}>{rotulo}</span>
      <CampoNumero className="field num" style={{ padding: "8px 10px" }} value={valor} aria-label={nome} onChange={onChange} />
    </label>
  );
}

function RotinaSheet({
  base,
  onClose,
  onPronto,
}: {
  base: Routine | null;
  onClose: () => void;
  onPronto: () => void;
}) {
  const [nome, setNome] = useState(base?.name ?? "");
  const [itens, setItens] = useState(
    base?.exercises.map((e) => ({
      exercise_id: e.exercise_id,
      name: e.name,
      target_sets: e.target_sets ?? 3,
      target_reps: e.target_reps ?? 10,
      progression_type: e.progression_type,
      rep_min: e.rep_min ?? e.target_reps ?? 8,
      rep_max: e.rep_max ?? (e.target_reps ?? 8) + 4,
      set_min: e.set_min ?? e.target_sets ?? 3,
      set_max: e.set_max ?? (e.target_sets ?? 3) + 2,
      load_step_kg: e.load_step_kg ?? 2.5,
    })) ?? [],
  );
  const [buscando, setBuscando] = useState(false);

  const salvar = useMutation({
    mutationFn: () => {
      const corpo = {
        name: nome.trim(),
        exercises: itens.map((i) => ({
          exercise_id: i.exercise_id,
          target_sets: i.progression_type === "triple" ? i.set_min : i.target_sets,
          target_reps: i.progression_type === "double" || i.progression_type === "triple" ? i.rep_min : i.target_reps,
          progression_type: i.progression_type,
          rep_min: faixa(i.progression_type) ? i.rep_min : null,
          rep_max: faixa(i.progression_type) ? i.rep_max : null,
          set_min: i.progression_type === "triple" ? i.set_min : null,
          set_max: i.progression_type === "triple" ? i.set_max : null,
          load_step_kg: i.load_step_kg,
        })),
      };
      return base ? patch(`/training/routines/${base.id}`, corpo) : post("/training/routines", corpo);
    },
    onSuccess: onPronto,
  });
  const arquivar = useMutation({
    mutationFn: () => del(`/training/routines/${base!.id}`),
    onSuccess: onPronto,
  });

  if (buscando) {
    return (
      <EscolherExercicio
        onClose={() => setBuscando(false)}
        onEscolher={(e) => {
          setItens((l) => [...l, { ...itemNovo, exercise_id: e.id, name: e.name }]);
          setBuscando(false);
        }}
      />
    );
  }

  return (
    <Sheet
      title={base ? base.name : "Nova rotina"}
      subtitle="os exercícios do dia, na ordem"
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={!nome.trim() || itens.length === 0 || salvar.isPending}
          onClick={() => salvar.mutate()}
        >
          {salvar.isPending ? "Salvando…" : "Salvar"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4 overflow-y-auto">
        <label className="grid gap-1.5">
          <span className="fld-label">Nome</span>
          <input
            className="field"
            value={nome}
            placeholder="Treino A — peito e tríceps"
            onChange={(e) => setNome(e.target.value)}
          />
        </label>

        <div className="grid gap-2">
          <div className="flex items-baseline justify-between">
            <span className="fld-label">Exercícios</span>
            <button className="btn btn-brand-ghost btn-sm" onClick={() => setBuscando(true)}>
              + exercício
            </button>
          </div>
          {itens.length === 0 && (
            <p style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13.5 }}>
              Nenhum ainda. A sessão nasce desta lista já montada.
            </p>
          )}
          {itens.map((i, idx) => {
            const muda = (p: Partial<ItemRotina>) =>
              setItens((l) => l.map((x, j) => (j === idx ? { ...x, ...p } : x)));
            return (
              <div key={idx} className="grid gap-2" style={{ background: "var(--card-2)", borderRadius: 14, padding: 10 }}>
                <div className="flex items-center justify-between gap-2">
                  <span className="food-name truncate">{i.name}</span>
                  <button
                    className="btn btn-ghost btn-sm btn-pill"
                    aria-label={`tirar ${i.name}`}
                    onClick={() => setItens((l) => l.filter((_, j) => j !== idx))}
                  >
                    <IconMinus size={16} />
                  </button>
                </div>
                <Segmented<ProgressionKind>
                  label={`progressão de ${i.name}`}
                  value={i.progression_type}
                  onChange={(v) => muda({ progression_type: v })}
                  options={[
                    { value: "none", label: "Fixa" },
                    { value: "linear", label: "Linear" },
                    { value: "double", label: "Dupla" },
                    { value: "triple", label: "Tripla" },
                  ]}
                />
                <div className="grid gap-2" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  {i.progression_type === "triple" ? (
                    <>
                      <Campo rotulo="séries de" valor={i.set_min} onChange={(v) => muda({ set_min: v })} nome={`séries mínimas de ${i.name}`} />
                      <Campo rotulo="até" valor={i.set_max} onChange={(v) => muda({ set_max: v })} nome={`séries máximas de ${i.name}`} />
                    </>
                  ) : (
                    <Campo rotulo="séries" valor={i.target_sets} onChange={(v) => muda({ target_sets: v })} nome={`séries de ${i.name}`} />
                  )}
                  {faixa(i.progression_type) ? (
                    <>
                      <Campo rotulo="reps de" valor={i.rep_min} onChange={(v) => muda({ rep_min: v })} nome={`repetições mínimas de ${i.name}`} />
                      <Campo rotulo="até" valor={i.rep_max} onChange={(v) => muda({ rep_max: v })} nome={`repetições máximas de ${i.name}`} />
                    </>
                  ) : (
                    <Campo rotulo="reps" valor={i.target_reps} onChange={(v) => muda({ target_reps: v })} nome={`repetições de ${i.name}`} />
                  )}
                  {i.progression_type !== "none" && (
                    <Campo rotulo="sobe (kg)" valor={i.load_step_kg} onChange={(v) => muda({ load_step_kg: v })} nome={`quanto sobe a carga de ${i.name}`} />
                  )}
                </div>
                {i.progression_type !== "none" && (
                  <p style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-2)" }}>{explicaProgressao(i.progression_type)}</p>
                )}
              </div>
            );
          })}
        </div>

        {salvar.isError && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
            {(salvar.error as Error).message}
          </p>
        )}

        {base && (
          <button
            className="btn btn-danger btn-sm"
            style={{ justifySelf: "start" }}
            disabled={arquivar.isPending}
            onClick={() => arquivar.mutate()}
          >
            <IconUndo size={15} /> Arquivar rotina
          </button>
        )}
      </div>
    </Sheet>
  );
}

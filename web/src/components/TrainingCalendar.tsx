import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { del, get, put } from "../lib/api";
import type { TrainingCalendarDay, TrainingCalendarMonth, TrainingFrequency, TrainingSchedule } from "../lib/types";
import { IconCheck, IconChevronLeft, IconChevronRight, IconClose } from "../lib/icons";

const weekdays = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
const weekdaysLong = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"];
const statusLabel = { done: "fui", missed: "não fui", pending: "planejado", rest: "descanso" };

function StatusBadge({ status, label }: { status: TrainingCalendarDay["status"]; label?: string }) {
  return (
    <span className={`training-calendar-status is-${status}`}>
      {status === "done" && <IconCheck size={15} />}
      {status === "missed" && <IconClose size={15} />}
      {status === "pending" && <span className="training-calendar-pending-mark" aria-hidden="true" />}
      {status === "rest" && <span aria-hidden="true">–</span>}
      {label ?? statusLabel[status]}
    </span>
  );
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat("pt-BR", { day: "numeric", month: "long" }).format(new Date(`${value}T12:00:00`));
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Não foi possível salvar. Tente de novo.";
}

export function TrainingCalendar() {
  const qc = useQueryClient();
  const [view, setView] = useState<{ year: number; month: number } | null>(null);
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [openedExplanation, setOpenedExplanation] = useState<"done" | "missed" | null>(null);
  const [editingSchedule, setEditingSchedule] = useState(false);
  const [draftWeekdays, setDraftWeekdays] = useState<number[]>([]);

  const calendar = useQuery({
    queryKey: ["training-calendar", view?.year, view?.month],
    queryFn: () => get<TrainingCalendarMonth>(
      `/training/calendar${view ? `?year=${view.year}&month=${view.month}` : ""}`,
    ),
  });
  const schedule = useQuery({ queryKey: ["training-calendar-schedule"],
    queryFn: () => get<TrainingSchedule>("/training/calendar/schedule") });
  const frequency = useQuery({ queryKey: ["training-calendar-frequency"],
    queryFn: () => get<TrainingFrequency>("/training/calendar/summary") });
  const timezone = useQuery({ queryKey: ["auth-timezone"],
    queryFn: () => get<{ timezone: string }>("/auth/timezone") });
  const deviceTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["training-calendar"] });
    qc.invalidateQueries({ queryKey: ["training-calendar-schedule"] });
    qc.invalidateQueries({ queryKey: ["training-calendar-frequency"] });
  };
  const saveSchedule = useMutation({
    mutationFn: () => put<TrainingSchedule>("/training/calendar/schedule", { weekdays: draftWeekdays }),
    onSuccess: (saved) => {
      qc.setQueryData(["training-calendar-schedule"], saved);
      refresh();
      setEditingSchedule(false);
    },
  });
  const markAttendance = useMutation({
    mutationFn: ({ day, attended }: { day: string; attended: boolean }) =>
      put(`/training/calendar/${day}/attendance`, { attended }),
    onSuccess: refresh,
  });
  const setPlanned = useMutation({
    mutationFn: ({ day, planned }: { day: string; planned: boolean }) =>
      put(`/training/calendar/${day}/planned`, { planned }),
    onSuccess: refresh,
  });
  const resetPlanned = useMutation({
    mutationFn: (day: string) => del(`/training/calendar/${day}/planned`),
    onSuccess: refresh,
  });

  const selected = calendar.data?.days.find((day) => day.date === selectedDate) ?? null;
  const busy = markAttendance.isPending || setPlanned.isPending || resetPlanned.isPending;
  const actionError = saveSchedule.error || markAttendance.error || setPlanned.error || resetPlanned.error;
  const firstWeekday = calendar.data
    ? (new Date(calendar.data.year, calendar.data.month - 1, 1).getDay() + 6) % 7
    : 0;

  const moveMonth = (delta: number) => {
    if (!calendar.data) return;
    const next = new Date(calendar.data.year, calendar.data.month - 1 + delta, 1);
    setView({ year: next.getFullYear(), month: next.getMonth() + 1 });
    setSelectedDate(null);
  };

  return (
    <section className="card mt-4 training-calendar" aria-label="calendário de treinos">
      <div className="card-pad">
        <div className="flex items-center justify-between gap-3">
          <h2 style={{ fontSize: 17, fontWeight: 800 }}>Calendário de treinos</h2>
          <button className="btn btn-sm" type="button" disabled={schedule.isPending} onClick={() => {
            if (!editingSchedule) setDraftWeekdays(schedule.data?.weekdays ?? []);
            setEditingSchedule(!editingSchedule);
          }}>
            {editingSchedule ? "Fechar" : "Definir dias"}
          </button>
        </div>
        {timezone.data && deviceTimezone && timezone.data.timezone !== deviceTimezone && (
          <p className="training-calendar-hint">
            O calendário usa {timezone.data.timezone.replaceAll("_", " ")}.{" "}
            <Link to="/ajustes" style={{ color: "var(--brand-on-card)", textDecoration: "underline" }}>
              Usar fuso deste aparelho
            </Link>
          </p>
        )}
        {frequency.data && (
          <div className="training-calendar-stats" aria-label="frequência">
            {(["week", "month", "year"] as const).map((period) => (
              <div key={period} className="training-calendar-stat">
                <strong className="num">{frequency.data[period].visits}</strong>
                <span>{period === "week" ? "esta semana" : period === "month" ? "este mês" : "este ano"}</span>
              </div>
            ))}
          </div>
        )}
        {frequency.data && frequency.data.week.planned_elapsed > 0 && (
          <p className="training-calendar-adherence">
            <span className="num">{frequency.data.week.planned_done} de {frequency.data.week.planned_elapsed}</span>{" "}
            dias planejados cumpridos nesta semana
          </p>
        )}
        {frequency.isError && (
          <p className="training-calendar-error" role="alert">Não foi possível carregar a frequência.</p>
        )}
        {schedule.data && !schedule.data.effective_from && !editingSchedule && (
          <p className="training-calendar-hint">Defina seus dias de treino para ver as faltas no calendário.</p>
        )}

        {editingSchedule && (
          <div className="training-calendar-schedule">
            {schedule.isError && (
              <p className="training-calendar-error" role="alert">Não foi possível carregar seus dias de treino.</p>
            )}
            <p>Em quais dias você costuma treinar?</p>
            <div className="training-calendar-weekday-picker" role="group" aria-label="dias de treino">
              {weekdays.map((label, index) => {
                const weekday = index + 1;
                const active = draftWeekdays.includes(weekday);
                return (
                  <button key={weekday} type="button" className={active ? "selected" : ""}
                    aria-pressed={active} aria-label={weekdaysLong[index]}
                    onClick={() => setDraftWeekdays(active
                      ? draftWeekdays.filter((day) => day !== weekday)
                      : [...draftWeekdays, weekday].sort())}>
                    {label}
                  </button>
                );
              })}
            </div>
            <p className="training-calendar-hint">
              {schedule.data?.effective_from
                ? "Mudanças no plano semanal valem a partir de amanhã."
                : "Escolha os dias para começar seu plano."}
            </p>
            <button type="button" className="btn btn-primary" disabled={saveSchedule.isPending}
              onClick={() => saveSchedule.mutate()}>
              Salvar dias
            </button>
          </div>
        )}

        {calendar.data ? (
          <>
            <div className="training-calendar-month-bar">
              <button type="button" className="training-calendar-nav" aria-label="Mês anterior"
                onClick={() => moveMonth(-1)}><IconChevronLeft size={20} /></button>
              <h3 className="training-calendar-month-title">
                {new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric" })
                  .format(new Date(calendar.data.year, calendar.data.month - 1, 1))}
              </h3>
              <button type="button" className="training-calendar-nav" aria-label="Próximo mês"
                onClick={() => moveMonth(1)}><IconChevronRight size={20} /></button>
            </div>
            <div className="training-calendar-grid" role="group" aria-label="dias do mês">
              {weekdays.map((weekday, index) => (
                <span className="training-calendar-weekday" key={index} aria-label={weekdaysLong[index]}>{weekday}</span>
              ))}
              {Array.from({ length: firstWeekday }, (_, index) => <span key={`gap-${index}`} aria-hidden="true" />)}
              {calendar.data.days.map((day: TrainingCalendarDay) => (
                <button key={day.date} type="button"
                  className={`training-calendar-day is-${day.status}${day.date === calendar.data?.today ? " is-today" : ""}${selectedDate === day.date ? " is-selected" : ""}`}
                  aria-label={`${dateLabel(day.date)}: ${day.status === "pending" && !day.planned ? "resultado amanhã" : statusLabel[day.status]}`}
                  aria-pressed={selectedDate === day.date}
                  onClick={() => setSelectedDate(day.date)}>
                  <span className="num">{Number(day.date.slice(-2))}</span>
                  {day.status === "done" && <IconCheck size={15} />}
                  {day.status === "missed" && <IconClose size={14} />}
                  {day.status === "pending" && <span className="training-calendar-pending-mark" />}
                </button>
              ))}
            </div>
            <div className="training-calendar-explanations" aria-label="Como funciona a presença no treino">
              <button type="button" className="training-calendar-explanation is-done"
                aria-pressed={openedExplanation === "done"}
                onClick={() => setOpenedExplanation("done")}>
                <span className="training-calendar-explanation-icon"><IconCheck size={21} /></span>
                <span><strong>Fui</strong><small>✓ automático amanhã</small></span>
              </button>
              <button type="button" className="training-calendar-explanation is-missed"
                aria-pressed={openedExplanation === "missed"}
                onClick={() => setOpenedExplanation("missed")}>
                <span className="training-calendar-explanation-icon"><IconClose size={21} /></span>
                <span><strong>Não fui</strong><small>× automático amanhã</small></span>
              </button>
            </div>
            <p className="training-calendar-explanation-text" role="status">
              {openedExplanation === "done"
                ? "O ✓ aparece no dia seguinte ao treino, após concluir a sessão ou registrar uma série."
                : openedExplanation === "missed"
                  ? "O × aparece no dia seguinte se era um dia planejado e não houve treino. Não precisa marcar."
                  : "O resultado de cada dia aparece no dia seguinte. Toque em Fui ou Não fui para entender."}
            </p>
            <p className="training-calendar-legend">○ pendente · sem marca: descanso</p>
            {selected && (
              <div className="training-calendar-detail">
                <div className="training-calendar-detail-header">
                  <strong>{dateLabel(selected.date)}</strong>
                  <StatusBadge status={selected.status}
                    label={selected.status === "pending" && !selected.planned ? "resultado amanhã" : undefined} />
                </div>
                {selected.workout && (
                  <p>{selected.date === calendar.data.today
                    ? "Treino registrado. A presença aparece amanhã."
                    : "Treino registrado neste dia."}</p>
                )}
                {selected.overridden && (
                  <p>{selected.planned ? "Planejado só para este dia" : "Descanso só para este dia"}; seus dias da semana não mudam.</p>
                )}
                {selected.date < calendar.data.today && !selected.workout && (
                  <button type="button" className="btn btn-sm" disabled={busy}
                    onClick={() => markAttendance.mutate({ day: selected.date, attended: !selected.manual })}>
                    {selected.manual ? "Desfazer presença" : "✓ Corrigir: eu fui"}
                  </button>
                )}
                {selected.date >= calendar.data.today && (
                  <div className="training-calendar-detail-actions">
                    <button type="button" className="btn btn-sm" disabled={busy}
                      onClick={() => setPlanned.mutate({ day: selected.date, planned: !selected.planned })}>
                      {selected.planned ? "Tirar do plano" : "Planejar este dia"}
                    </button>
                    {selected.overridden && (
                      <button type="button" className="btn btn-brand-ghost btn-sm" disabled={busy}
                        onClick={() => resetPlanned.mutate(selected.date)}>
                        Voltar ao plano semanal
                      </button>
                    )}
                  </div>
                )}
              </div>
            )}
          </>
        ) : calendar.isPending ? (
          <div className="skeleton mt-4" style={{ height: 270 }} />
        ) : (
          <p className="training-calendar-error">Não foi possível carregar o calendário.</p>
        )}
        {actionError && <p className="training-calendar-error" role="alert">{errorText(actionError)}</p>}
      </div>
    </section>
  );
}

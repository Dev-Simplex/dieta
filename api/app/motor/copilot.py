"""Deterministic, read-only training summary and supportive messages."""

from __future__ import annotations

import calendar
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from .training import session_volume
from .training_calendar import CalendarDay
from .types import WorkoutSet

QUOTES = {
    "plato_victory": (
        "Vencer a si mesmo é a primeira e a melhor de todas as vitórias.",
        "Platão",
        "Leis, 626e",
    ),
    "alexander_glorious": (
        "São gloriosos os feitos de quem enfrenta o esforço e o perigo.",
        "Alexandre, o Grande",
        "Arriano, Anábase, 5.26",
    ),
    "alexander_luxury": (
        "Viver no luxo é servil; esforçar-se é digno de reis.",
        "Alexandre, o Grande",
        "Plutarco, Vida de Alexandre, 40",
    ),
    "virgil_can": ("Podem, porque acreditam que podem.", "Virgílio", "Eneida, 5.231"),
    "epictetus_habit": (
        "Todo hábito se mantém e cresce com as ações que lhe correspondem.",
        "Epicteto",
        "Discursos, 2.18",
    ),
    "caesar_victory": ("Vim, vi, venci.", "Júlio César", "Suetônio, Vida de Júlio César, 37"),
    "ovid_drop": ("A gota fura a pedra.", "Ovídio", "Cartas do Ponto, 4.10"),
    "hesiod_little": (
        "Some pouco ao pouco, muitas vezes, e logo o pouco vira muito.",
        "Hesíodo",
        "Os Trabalhos e os Dias, 361",
    ),
    "epictetus_sudden": (
        "Nada grande nasce de repente, nem um cacho de uvas ou um figo.",
        "Epicteto",
        "Discursos, 1.15",
    ),
    "virgil_better": ("Aguentem firme e guardem-se para dias melhores.", "Virgílio", "Eneida, 1.207"),
    "marcus_obstacle": (
        "O obstáculo no caminho nos ajuda a seguir o caminho.",
        "Marco Aurélio",
        "Meditações, 5.20",
    ),
    "marcus_difficult": (
        "Se algo é difícil para você, não pense que é impossível.",
        "Marco Aurélio",
        "Meditações, 6.19",
    ),
    "horace_begin": ("Quem começou já tem metade feita.", "Horácio", "Epístolas, 1.2.40"),
    "plato_begin": ("O começo é a parte mais importante de qualquer obra.", "Platão", "A República, 377a"),
    "virgil_luck": ("A sorte ajuda quem ousa.", "Virgílio", "Eneida, 10.284"),
    "seneca_dare": (
        "Não é por serem difíceis que não ousamos; é por não ousarmos que são difíceis.",
        "Sêneca",
        "Cartas a Lucílio, 104.26",
    ),
    "seneca_wind": (
        "Nenhum vento é favorável para quem não sabe a que porto vai.",
        "Sêneca",
        "Cartas a Lucílio, 71.3",
    ),
    "proverbs_self": (
        "Quem domina a si mesmo vale mais do que quem conquista uma cidade.",
        "Provérbios",
        "16:32",
    ),
    "proverbs_rise": ("O justo cai sete vezes e se levanta.", "Provérbios", "24:16"),
}

DAY_PAIRS = {
    "improved": (
        ("Você passou a sua própria marca.", "plato_victory"),
        ("A disputa era só sua, e você ganhou.", "proverbs_self"),
        ("Você acreditou, e a marca subiu.", "virgil_can"),
        ("Chegou, treinou e se superou.", "caesar_victory"),
        ("Subir a marca custa esforço, e você foi lá.", "alexander_glorious"),
    ),
    "done": (
        ("Mais um treino feito, e o hábito fica mais forte.", "epictetus_habit"),
        ("Dava para deixar para depois, e você escolheu treinar.", "alexander_luxury"),
        ("Mais um treino na conta. É assim que se chega longe.", "hesiod_little"),
        ("Treino feito. A constância trabalha por você.", "ovid_drop"),
        ("Você apareceu e fez a sua parte.", "alexander_glorious"),
    ),
    "below": (
        ("Hoje pesou mais que da última vez, e isso acontece.", "marcus_difficult"),
        ("Hoje rendeu menos, e você veio mesmo assim. Guarde energia para o próximo.", "virgil_better"),
        ("Um dia mais fraco faz parte de um caminho longo.", "epictetus_sudden"),
        ("Hoje rendeu menos, mas o dia difícil também conta.", "marcus_obstacle"),
    ),
    "missed_yesterday": (
        ("Senti sua falta no treino de ontem. Vamos retomar?", "proverbs_rise"),
        ("Ontem algo ficou no caminho. Dá para seguir a partir daqui.", "marcus_obstacle"),
        ("Vi que ontem você não treinou. Hoje é outro dia.", "virgil_better"),
    ),
    "away": (
        ("Vi que você não tem treinado muito. Dá para voltar quando quiser.", "proverbs_rise"),
        ("Vi que faz um tempo sem treinar. O primeiro passo é o que mais vale.", "horace_begin"),
        ("Vi que os treinos ficaram mais raros. Um treino curto já conta.", "hesiod_little"),
        ("Vi que você deu uma parada. Voltar costuma parecer mais difícil do que é.", "seneca_dare"),
        ("Vi que os treinos diminuíram. Não precisa voltar com tudo: vá aos poucos.", "ovid_drop"),
    ),
    "rest": (
        ("Hoje é descanso, e resultado também precisa de tempo.", "epictetus_sudden"),
        ("Hoje é descanso. Recupere as forças para o próximo treino.", "virgil_better"),
        ("Hoje é pausa. O que você já fez continua somando.", "hesiod_little"),
        ("Hoje é descanso. Constância também é saber parar e voltar.", "ovid_drop"),
    ),
    "planned": (
        ("Tem treino hoje. Começar é a parte que mais pesa.", "horace_begin"),
        ("Seu treino está marcado para hoje. Só falta começar.", "plato_begin"),
        ("Tem treino hoje, e a primeira série está nas suas mãos.", "virgil_luck"),
        ("Tem treino hoje. Se bater preguiça, comece por uma série.", "seneca_dare"),
        ("Você já sabe o rumo de hoje: tem treino marcado.", "seneca_wind"),
    ),
    "in_progress": (
        ("Você já começou, e isso era o mais difícil.", "horace_begin"),
        ("Você está no meio do treino. Confie na próxima série.", "virgil_can"),
        ("O esforço de agora é o que faz a diferença.", "alexander_glorious"),
        ("Se a série pesar, respire e siga no seu ritmo.", "marcus_difficult"),
    ),
    "empty": (
        ("Todo mundo começa do zero, no próprio tempo.", "plato_begin"),
        ("O primeiro treino é o passo mais importante.", "horace_begin"),
        ("Escolha um treino simples para ter um rumo.", "seneca_wind"),
    ),
}


def _pair_kind(kind: str, missed_yesterday: bool) -> str:
    return "missed_yesterday" if kind == "planned" and missed_yesterday else kind


def _day_pair(today: date, kind: str, *, missed_yesterday: bool = False) -> tuple[str, dict[str, str]]:
    pairs = DAY_PAIRS[_pair_kind(kind, missed_yesterday)]
    context, quote_key = pairs[today.toordinal() % len(pairs)]
    text, author, source = QUOTES[quote_key]
    return context, {"text": text, "author": author, "source": source}


def quote_for_day(today: date, kind: str, *, missed_yesterday: bool = False) -> dict[str, str]:
    return _day_pair(today, kind, missed_yesterday=missed_yesterday)[1]


@dataclass(frozen=True)
class TrainingSet:
    date: date
    name: str
    set: WorkoutSet


@dataclass(frozen=True)
class Bounds:
    start: date
    end: date
    previous_start: date
    previous_end: date


def period_bounds(today: date) -> dict[str, Bounds]:
    week = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    previous_month_end = month - timedelta(days=1)
    previous_month = previous_month_end.replace(day=1)
    year = today.replace(month=1, day=1)
    previous_year_end = date(
        today.year - 1,
        today.month,
        min(today.day, calendar.monthrange(today.year - 1, today.month)[1]),
    )
    return {
        "day": Bounds(today, today, today - timedelta(days=1), today - timedelta(days=1)),
        "week": Bounds(week, today, week - timedelta(days=7), today - timedelta(days=7)),
        "month": Bounds(
            month,
            today,
            previous_month,
            previous_month.replace(day=min(today.day, previous_month_end.day)),
        ),
        "year": Bounds(year, today, date(today.year - 1, 1, 1), previous_year_end),
    }


def _volume_text(value: Decimal) -> str:
    formatted = f"{value.quantize(Decimal('0.01')):,.2f}".rstrip("0").rstrip(".")
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def _training_text(count: int) -> str:
    return f"{count} {'treino' if count == 1 else 'treinos'}"


def _period_name(period: str) -> tuple[str, str, str]:
    return {
        "week": ("nesta semana", "na semana passada", "da semana passada"),
        "month": ("neste mês", "no mês passado", "do mês passado"),
        "year": ("neste ano", "no ano passado", "do ano passado"),
    }[period]


def _message(kind: str, title: str, text: str) -> dict[str, str]:
    assert len(title) <= 45 and len(text) <= 120, (kind, title, text)
    return {"kind": kind, "title": title, "text": text}


def _is_away(
    today: date,
    attended: set[date],
    sets: Sequence[TrainingSet],
    days: Sequence[CalendarDay],
    open_today: bool,
    has_ever_training: bool,
) -> bool:
    activity = {day for day in attended if day <= today}
    activity.update(entry.date for entry in sets if entry.set.done and entry.date <= today)
    if open_today or today in activity or not (has_ever_training or activity):
        return False
    if not activity:
        return True
    days_since_activity = (today - max(activity)).days
    if days_since_activity >= 7:
        return True
    if days_since_activity < 3:
        return False
    start = today - timedelta(days=14)
    recent = [day for day in days if start <= day["date"] < today]
    missed = sum(day["status"] == "missed" for day in recent)
    fulfilled = sum(day["planned"] and day["attended"] for day in recent)
    return missed >= 2 and missed > fulfilled


def _day_message(
    today: date,
    trained: bool,
    open_today: bool,
    planned_today: bool,
    missed_yesterday: bool,
    has_training_context: bool,
    improved: list[str],
    below: bool,
    away: bool = False,
) -> dict[str, str]:
    variant = today.toordinal() % 3
    if open_today:
        kind, titles = (
            "in_progress",
            (
                "Treino em andamento",
                "Você está em movimento",
                "Seu treino está aberto",
            ),
        )
    elif trained and improved:
        kind, titles = (
            "improved",
            (
                "Hoje você superou o você de antes",
                "Parabéns, você se superou hoje",
                "Você foi além da última vez",
            ),
        )
    elif trained and below:
        kind, titles = (
            "below",
            (
                "Hoje não foi seu melhor, e tudo bem",
                "Nem todo dia é de recorde",
                "Você esteve presente hoje",
            ),
        )
    elif trained:
        kind, titles = "done", ("Treino feito hoje", "Você treinou hoje", "Mais um dia de treino")
    elif away:
        kind, titles = "away", ("Bom ter você aqui", "Dá para recomeçar", "O caminho continua aberto")
    elif planned_today:
        kind = "planned"
        titles = (
            ("Hoje é uma nova chance", "Um novo dia para treinar", "Seu treino espera por você")
            if missed_yesterday
            else ("Treino planejado para hoje", "Hoje tem treino no plano", "Seu treino está no calendário")
        )
    elif missed_yesterday:
        kind, titles = "missed_yesterday", ("Hoje é um novo dia", "Siga no seu ritmo", "Tudo bem recomeçar")
    elif has_training_context:
        kind, titles = "rest", ("Descansar também é treinar", "Hoje é dia de descanso", "Seu descanso conta")
    else:
        kind, titles = (
            "empty",
            (
                "Seu caminho começa aqui",
                "Um passo de cada vez",
                "Ainda não há treino hoje",
            ),
        )
    context, _quote = _day_pair(today, kind, missed_yesterday=missed_yesterday)
    if kind == "improved":
        name = improved[0]
        subject = name if len(name) <= 42 else "Um exercício"
        context = f"{subject} superou a última vez. {context}"
    return _message(kind, titles[variant], context)


def _period_message(
    period: str, today: date, current: dict[str, Any], previous: dict[str, Any]
) -> dict[str, str]:
    variant = today.toordinal() % 3
    now, before, origin = _period_name(period)
    days = current["training_days"]
    old_days = previous["training_days"]
    volume = current["volume_kg"]
    old_volume = previous["volume_kg"]
    if days == 0 and old_days == 0:
        titles = ["Um dia de cada vez", "Seu ritmo é seu", "Há tempo para começar"]
        texts = [
            f"Ainda não há treinos {now} até aqui.",
            f"Nenhum treino registrado {now} até aqui.",
            f"Até aqui, ainda não há treino registrado {now}.",
        ]
        return _message("empty", titles[variant], texts[variant])
    if old_days == 0 and days > 0:
        titles = ["Você começou esta etapa", "Seu treino já começou", "Um começo para guardar"]
        texts = [
            f"{_training_text(days)} {now} até aqui; {before}, nenhum.",
            f"{_training_text(days)} {now}; nenhum {before} até o mesmo dia.",
            f"Até aqui, {_training_text(days)} {now}, contra nenhum {before}.",
        ]
        return _message("first", titles[variant], texts[variant])
    if days > old_days:
        titles = ["Você avançou", "Mais dias de treino", "Seu ritmo cresceu"]
        difference = days - old_days
        texts = [
            f"{_training_text(days)}, {difference} a mais que {before} até aqui.",
            f"Você fez {_training_text(days)} {now}: {difference} a mais que {before}.",
            f"{_training_text(days)} {now}; {difference} a mais que no trecho anterior.",
        ]
        return _message("ahead", titles[variant], texts[variant])
    if days == old_days and volume > old_volume:
        titles = ["Você avançou", "Mais volume no treino", "Seu volume cresceu"]
        texts = [
            f"{_training_text(days)}, como {before}; "
            f"{_volume_text(volume - old_volume)} kg a mais em volume.",
            f"{_training_text(days)} {now}; mais {_volume_text(volume - old_volume)} kg "
            f"de volume que {before}.",
            f"{_training_text(days)} em ambos os períodos; "
            f"{_volume_text(volume - old_volume)} kg a mais em volume {now}.",
        ]
        return _message("ahead", titles[variant], texts[variant])
    if days == old_days and volume == old_volume:
        titles = ["Você manteve o ritmo", "Ritmo constante", "Seu treino segue estável"]
        texts = [
            f"{_training_text(days)} e {_volume_text(volume)} kg; "
            "mesmos dias de treino e volume do trecho anterior.",
            f"{_training_text(days)} {now}; volume de {_volume_text(volume)} kg, como no trecho anterior.",
            f"Até aqui, {_training_text(days)} e {_volume_text(volume)} kg em ambos os períodos.",
        ]
        return _message("same", titles[variant], texts[variant])
    titles = ["Siga no seu ritmo", "Há tempo para avançar", "Cada treino conta"]
    if days < old_days:
        difference = old_days - days
        verb = "Falta" if difference == 1 else "Faltam"
        unit = "treino" if difference == 1 else "treinos"
        texts = [
            f"{verb} {difference} {unit} para igualar {_training_text(old_days)} {origin} até aqui.",
            f"{_training_text(days)} {now}; {verb.lower()} {difference} {unit} para igualar "
            f"{_training_text(old_days)} {origin}.",
            f"{verb} {difference} {unit} para repetir {_training_text(old_days)} {origin}.",
        ]
        return _message("behind", titles[variant], texts[variant])
    texts = [
        f"Faltam {_volume_text(old_volume - volume)} kg de volume para igualar o volume {origin} até aqui.",
        f"{_training_text(days)} {now}; faltam {_volume_text(old_volume - volume)} kg de volume "
        "para igualar o trecho anterior.",
        f"Volume {_volume_text(old_volume - volume)} kg abaixo {origin} até aqui; "
        f"{_training_text(days)} {now}.",
    ]
    return _message("behind", titles[variant], texts[variant])


def _exercise_comparison(today: date, sets: list[TrainingSet]) -> tuple[list[str], bool]:
    by_exercise_date: dict[tuple[str, date], list[WorkoutSet]] = defaultdict(list)
    names: dict[str, str] = {}
    for entry in sets:
        item = entry.set
        if not item.done or item.is_warmup or item.reps is None or item.reps <= 0:
            continue
        by_exercise_date[(item.exercise_id, entry.date)].append(item)
        names[item.exercise_id] = entry.name
    improved: list[str] = []
    below = False
    for exercise_id, day in sorted(key for key in by_exercise_date if key[1] == today):
        previous_dates = [d for eid, d in by_exercise_date if eid == exercise_id and d < day]
        if not previous_dates:
            continue
        current_sets = by_exercise_date[(exercise_id, day)]
        previous_sets = by_exercise_date[(exercise_id, max(previous_dates))]
        current_loads = [s.load_kg for s in current_sets if s.load_kg is not None]
        previous_loads = [s.load_kg for s in previous_sets if s.load_kg is not None]
        load_higher = bool(current_loads and previous_loads and max(current_loads) > max(previous_loads))
        load_lower = bool(current_loads and previous_loads and max(current_loads) < max(previous_loads))
        current_volume = session_volume(current_sets)
        previous_volume = session_volume(previous_sets)
        if load_higher or current_volume > previous_volume:
            improved.append(names[exercise_id])
        elif load_lower and current_volume < previous_volume:
            below = True
    return improved, below and not improved


def summarize(
    today: date,
    attended: set[date],
    sets: list[TrainingSet],
    diary_dates: set[date],
    *,
    planned_today: bool = False,
    missed_yesterday: bool = False,
    open_today: bool = False,
    has_training_context: bool = False,
    has_ever_training: bool = False,
    days: Sequence[CalendarDay] = (),
) -> dict[str, Any]:
    bounds = period_bounds(today)
    work_sets = [entry for entry in sets if entry.set.done and not entry.set.is_warmup]

    def metrics(start: date, end: date) -> dict[str, Any]:
        selected = [entry.set for entry in work_sets if start <= entry.date <= end]
        return {
            "training_days": sum(start <= day <= end for day in attended),
            "sets_done": len(selected),
            "volume_kg": session_volume(selected),
            "diary_days": sum(start <= day <= end for day in diary_dates),
        }

    improved, below = _exercise_comparison(today, work_sets)
    away = _is_away(today, attended, sets, days, open_today, has_ever_training)
    result: dict[str, Any] = {}
    for period, window in bounds.items():
        current = metrics(window.start, window.end)
        previous = metrics(window.previous_start, window.previous_end)
        message = (
            _day_message(
                today,
                today in attended,
                open_today,
                planned_today,
                missed_yesterday,
                has_training_context,
                improved,
                below,
                away,
            )
            if period == "day"
            else _period_message(period, today, current, previous)
        )
        result[period] = {
            "from": window.start,
            "to": window.end,
            "previous_from": window.previous_start,
            "previous_to": window.previous_end,
            "current": current,
            "previous": previous,
            "message": message,
        }
    result["day"]["improved_exercises"] = improved
    result["day"]["quote"] = quote_for_day(
        today,
        result["day"]["message"]["kind"],
        missed_yesterday=missed_yesterday,
    )
    return result

"""Deterministic, read-only training summary and supportive messages."""

from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from .training import session_volume
from .types import WorkoutSet

QUOTE_THEME_BY_KIND = {
    "improved": "achievement",
    "done": "achievement",
    "below": "patience",
    "missed_yesterday": "patience",
    "rest": "patience",
    "planned": "beginning",
    "in_progress": "beginning",
    "empty": "beginning",
}

QUOTES_BY_THEME = {
    "achievement": (
        ("Vencer a si mesmo é a primeira e a melhor de todas as vitórias.", "Platão", "Leis, 626e"),
        (
            "São gloriosos os feitos de quem enfrenta o esforço e o perigo.",
            "Alexandre, o Grande",
            "Arriano, Anábase, 5.26",
        ),
        (
            "Viver no luxo é servil; esforçar-se é digno de reis.",
            "Alexandre, o Grande",
            "Plutarco, Vida de Alexandre, 40",
        ),
        ("Podem, porque acreditam que podem.", "Virgílio", "Eneida, 5.231"),
        (
            "Todo hábito se mantém e cresce com as ações que lhe correspondem.",
            "Epicteto",
            "Discursos, 2.18",
        ),
        ("Vim, vi, venci.", "Júlio César", "Suetônio, Vida de Júlio César, 37"),
    ),
    "patience": (
        ("A gota fura a pedra.", "Ovídio", "Cartas do Ponto, 4.10"),
        (
            "Some pouco ao pouco, muitas vezes, e logo o pouco vira muito.",
            "Hesíodo",
            "Os Trabalhos e os Dias, 361",
        ),
        ("Nada grande nasce de repente, nem um cacho de uvas ou um figo.", "Epicteto", "Discursos, 1.15"),
        ("Aguentem firme e guardem-se para dias melhores.", "Virgílio", "Eneida, 1.207"),
        (
            "O obstáculo no caminho nos ajuda a seguir o caminho.",
            "Marco Aurélio",
            "Meditações, 5.20",
        ),
        (
            "Se algo é difícil para você, não pense que é impossível.",
            "Marco Aurélio",
            "Meditações, 6.19",
        ),
    ),
    "beginning": (
        ("Quem começou já tem metade feita.", "Horácio", "Epístolas, 1.2.40"),
        ("O começo é a parte mais importante de qualquer obra.", "Platão", "A República, 377a"),
        ("A sorte ajuda quem ousa.", "Virgílio", "Eneida, 10.284"),
        (
            "Não é por serem difíceis que não ousamos; é por não ousarmos que são difíceis.",
            "Sêneca",
            "Cartas a Lucílio, 104.26",
        ),
        (
            "Nenhum vento é favorável para quem não sabe a que porto vai.",
            "Sêneca",
            "Cartas a Lucílio, 71.3",
        ),
    ),
}


def quote_for_day(today: date, kind: str) -> dict[str, str]:
    quotes = QUOTES_BY_THEME[QUOTE_THEME_BY_KIND[kind]]
    text, author, source = quotes[today.toordinal() % len(quotes)]
    return {"text": text, "author": author, "source": source}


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


def _day_message(
    today: date,
    trained: bool,
    open_today: bool,
    planned_today: bool,
    missed_yesterday: bool,
    has_training_context: bool,
    improved: list[str],
    below: bool,
) -> dict[str, str]:
    variant = today.toordinal() % 3
    if open_today:
        choices = [
            ("Treino em andamento", "Sua sessão está aberta. Continue no seu ritmo."),
            ("Você está em movimento", "Seu treino começou. Uma série de cada vez."),
            ("Seu treino está aberto", "Siga no seu tempo; o que fizer hoje já conta."),
        ]
        return _message("in_progress", *choices[variant])
    if trained and improved:
        name = improved[0]
        subject = name if len(name) <= 42 else "Um exercício"
        choices = [
            (
                "Hoje você superou o você de antes",
                f"Parabéns! {subject} teve mais carga ou volume que na última vez.",
            ),
            ("Parabéns, você se superou hoje", f"{subject} superou a última vez em carga ou volume."),
            ("Você foi além da última vez", f"{subject} foi além da última vez em carga ou volume."),
        ]
        return _message("improved", *choices[variant])
    if trained and below:
        choices = [
            ("Hoje não foi seu melhor, e tudo bem", "Você apareceu, e isso conta. Sempre há um amanhã."),
            (
                "Nem todo dia é de recorde",
                "Hoje ficou abaixo da última vez. Descanse e volte amanhã com calma.",
            ),
            ("Você esteve presente hoje", "Nem todo dia rende igual. Amanhã é uma nova chance."),
        ]
        return _message("below", *choices[variant])
    if trained:
        choices = [
            ("Treino feito hoje", "Você dedicou tempo ao treino hoje. Isso conta."),
            ("Você treinou hoje", "Cada sessão registrada faz parte do caminho."),
            ("Mais um dia de treino", "O treino de hoje está registrado. Continue no seu ritmo."),
        ]
        return _message("done", *choices[variant])
    if planned_today:
        if missed_yesterday:
            choices = [
                ("Hoje é uma nova chance", "Ontem não deu. Seu treino está planejado para hoje."),
                ("Um novo dia para treinar", "Ontem não deu, e tudo bem. Hoje há um treino planejado."),
                ("Seu treino espera por você", "Ontem passou. Hoje você pode recomeçar no seu ritmo."),
            ]
        else:
            choices = [
                ("Treino planejado para hoje", "Quando puder, comece a sessão no seu ritmo."),
                ("Hoje tem treino no plano", "Seu próximo passo pode ser começar a sessão."),
                ("Seu treino está no calendário", "Hoje é um dia planejado para se movimentar."),
            ]
        return _message("planned", *choices[variant])
    if missed_yesterday:
        choices = [
            ("Hoje é um novo dia", "Ontem não deu. Você pode seguir no próximo treino."),
            ("Siga no seu ritmo", "O treino de ontem não aconteceu. Há sempre um próximo passo."),
            ("Tudo bem recomeçar", "Ontem ficou para trás. O próximo treino é uma nova chance."),
        ]
        return _message("missed_yesterday", *choices[variant])
    if has_training_context:
        choices = [
            ("Descansar também é treinar", "Seu corpo se recupera hoje para o próximo treino."),
            ("Hoje é dia de descanso", "Uma pausa também faz parte do seu caminho."),
            ("Seu descanso conta", "Aproveite o dia sem treino planejado para se recuperar."),
        ]
        return _message("rest", *choices[variant])
    choices = [
        ("Seu caminho começa aqui", "Quando quiser, planeje ou registre seu primeiro treino."),
        ("Um passo de cada vez", "Seu treino pode começar quando você estiver pronto."),
        ("Ainda não há treino hoje", "Você pode começar no seu tempo."),
    ]
    return _message("empty", *choices[variant])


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
    result["day"]["quote"] = quote_for_day(today, result["day"]["message"]["kind"])
    return result

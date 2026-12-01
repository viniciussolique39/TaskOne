"""Geração idempotente de ocorrências de tarefas recorrentes.

Cada ocorrência recebe um UUID determinístico (UUID v5) derivado do
identificador da regra e da data da ocorrência. Assim, servidor e aplicativo
geram exatamente o mesmo identificador para a mesma ocorrência, e a
sincronização nunca cria duplicidades (RN-001).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta

from shared.constants import Frequency

OCCURRENCE_NAMESPACE = uuid.UUID("6f1c3a4e-8d2b-4b7a-9a51-2f0e7c9d1b11")
MAX_OCCURRENCES_PER_RUN = 366


@dataclass(frozen=True)
class RecurrenceSpec:
    frequency: str
    interval: int
    start_date: date
    end_date: date | None = None
    count: int | None = None
    weekdays: tuple[int, ...] = ()  # 0 = segunda-feira


def occurrence_id(rule_id: str, occurrence_date: date) -> str:
    """Retorna o UUID determinístico de uma ocorrência."""
    name = f"{rule_id}:{occurrence_date.isoformat()}"
    return str(uuid.uuid5(OCCURRENCE_NAMESPACE, name))


def _step(spec: RecurrenceSpec, index: int) -> date:
    base = spec.start_date
    amount = index * max(spec.interval, 1)
    if spec.frequency == Frequency.DAILY:
        return base + relativedelta(days=amount)
    if spec.frequency == Frequency.WEEKLY:
        return base + relativedelta(weeks=amount)
    if spec.frequency == Frequency.MONTHLY:
        return base + relativedelta(months=amount)
    if spec.frequency == Frequency.YEARLY:
        return base + relativedelta(years=amount)
    raise ValueError(f"Frequência inválida: {spec.frequency}")


def occurrences_between(spec: RecurrenceSpec, start: date, end: date) -> list[date]:
    """Lista as datas de ocorrência no intervalo fechado [start, end].

    Para recorrência semanal com dias específicos (personalizada), percorre
    semana a semana respeitando o intervalo informado.
    """
    if end < start:
        return []
    results: list[date] = []
    if spec.frequency == Frequency.WEEKLY and spec.weekdays:
        week_start = spec.start_date - relativedelta(days=spec.start_date.weekday())
        produced = 0
        week = 0
        while len(results) < MAX_OCCURRENCES_PER_RUN:
            current_week = week_start + relativedelta(
                weeks=week * max(spec.interval, 1)
            )
            if current_week > end or _past_end(spec, current_week):
                break
            for weekday in sorted(set(spec.weekdays)):
                day = current_week + relativedelta(days=weekday)
                if day < spec.start_date:
                    continue
                if _past_end(spec, day) or (spec.count and produced >= spec.count):
                    return results
                produced += 1
                if start <= day <= end:
                    results.append(day)
            week += 1
        return results

    index = 0
    while len(results) < MAX_OCCURRENCES_PER_RUN:
        day = _step(spec, index)
        if day > end or _past_end(spec, day):
            break
        if spec.count and index >= spec.count:
            break
        if day >= start:
            results.append(day)
        index += 1
    return results


def _past_end(spec: RecurrenceSpec, day: date) -> bool:
    return spec.end_date is not None and day > spec.end_date

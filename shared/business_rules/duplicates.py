"""Detecção de cadastros semelhantes (aviso, nunca bloqueio automático)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from rapidfuzz import fuzz, utils

from shared.constants import DUPLICATE_SIMILARITY_THRESHOLD


@dataclass(frozen=True)
class Candidate:
    id: str
    title: str
    due_date: str | None
    due_time: str | None
    project_id: str | None
    category_id: str | None


@dataclass(frozen=True)
class SimilarMatch:
    id: str
    title: str
    score: float


def find_similar(
    title: str,
    due_date: str | None,
    project_id: str | None,
    category_id: str | None,
    candidates: Iterable[Candidate],
    due_time: str | None = None,
    threshold: int = DUPLICATE_SIMILARITY_THRESHOLD,
) -> list[SimilarMatch]:
    """Retorna tarefas parecidas, ordenadas pela pontuação.

    A similaridade textual é o critério principal. Coincidência de data,
    horário, projeto e categoria aumenta a pontuação; divergência de data
    explícita reduz, pois tarefas iguais em dias diferentes são legítimas.
    """
    matches: list[SimilarMatch] = []
    for item in candidates:
        score = fuzz.token_sort_ratio(
            title, item.title, processor=utils.default_process
        )
        if due_date and item.due_date:
            score += 5 if due_date == item.due_date else -15
        if due_time and item.due_time and due_time == item.due_time:
            score += 3
        if project_id and project_id == item.project_id:
            score += 3
        if category_id and category_id == item.category_id:
            score += 2
        if score >= threshold:
            matches.append(SimilarMatch(item.id, item.title, min(score, 100.0)))
    return sorted(matches, key=lambda match: match.score, reverse=True)

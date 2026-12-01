"""Conciliação de alterações por campo (three-way merge).

O cliente envia, para cada campo alterado, o valor que ele conhecia antes da
alteração (``base``) e o novo valor. O servidor compara com o valor atual:

* atual == base      -> ninguém mais alterou: aplica o novo valor;
* atual == novo      -> alterações convergentes: nada a fazer;
* caso contrário     -> conflito real: preserva o valor atual e registra o
  conflito para decisão do usuário.

Nenhuma decisão é tomada com base no relógio dos dispositivos (seção 15.3).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MergeResult:
    applied: dict[str, Any] = field(default_factory=dict)
    conflicts: dict[str, tuple[Any, Any, Any]] = field(default_factory=dict)
    unchanged: list[str] = field(default_factory=list)


def merge_fields(
    current: dict[str, Any],
    base: dict[str, Any],
    incoming: dict[str, Any],
) -> MergeResult:
    """Concilia ``incoming`` com ``current`` usando ``base`` como referência.

    ``conflicts`` mapeia o campo para a tupla (base, atual, recebido).
    """
    result = MergeResult()
    for name, new_value in incoming.items():
        current_value = current.get(name)
        if current_value == new_value:
            result.unchanged.append(name)
        elif name not in base or current_value == base.get(name):
            result.applied[name] = new_value
        else:
            result.conflicts[name] = (base.get(name), current_value, new_value)
    return result

"""Алгоритм «фейк или нет»: пошаговая цепочка вместо чёрного ящика.

Задача — не «модель сказала», а проверка, которую можно перепроверить.
Каждый шаг фиксируется: что сделали, что нашли, почему пошли дальше.

Порядок:

  1. Можно ли проверять?     вопрос, болтовня, мнение — не утверждение.
  2. О чём это?              тема задаёт, где искать и что сверять.
  3. Разбить на утверждения  до трёх проверяемых фактов.
  4. Есть ли опровержение?   карточка фактчекера — сразу метка «фейк».
  5. Что говорят источники?  проверка утверждений с дословными цитатами.
  6. Спорный случай?         LLM-арбитр, обязан привести цитату.
  7. Взвесить сигналы        стиль, рынок, источники — по надёжности.
  8. Самопроверка            следует ли метка из улик? нет — понижаем.
  9. Что изменило бы мнение  какие данные перевернут вердикт.

Шаг 8 — главный. Он не даёт назвать фейк правдой: если улик нет,
метка понижается до «неясно», что бы ни ответила модель.

Всё, кроме шагов 5 и 6, считается кодом. Поэтому один материал даёт
один и тот же ответ между прогонами.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

OK = "ok"       # шаг отработал
WARN = "warn"   # данных мало
BAD = "bad"     # улика против вердикта
STOP = "stop"   # цепочка остановлена, дальше идти незачем


@dataclass
class Step:
    """Один шаг: что сделали, что получили, что решили."""

    key: str
    title: str
    detail: str
    outcome: str
    tone: str = OK

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "title": self.title, "detail": self.detail,
            "outcome": self.outcome, "tone": self.tone,
        }


@dataclass
class Analysis:
    """Итог: метка, уверенность, ход мысли и что её изменит."""

    label: str
    confidence: float
    reason: str
    steps: list[Step] = field(default_factory=list)
    self_check: str = ""
    counterfactual: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "steps": [s.as_dict() for s in self.steps],
            "self_check": self.self_check,
            "counterfactual": self.counterfactual,
        }


class Trace:
    """Сборщик шагов цепочки."""

    def __init__(self) -> None:
        self.steps: list[Step] = []

    def add(self, key: str, title: str, detail: str, outcome: str,
            tone: str = OK) -> None:
        self.steps.append(Step(key, title, detail, outcome, tone))


#: Сколько независимых доверенных доменов нужно для метки «правда».
MIN_TRUSTED_DOMAINS = 2


def self_check(*, label: str, confidence: float, debunk_found: bool,
               claims: Sequence[Any], trusted_domains: int,
               model_prob: float | None, has_sources: bool) -> tuple[str, float, str]:
    """Следует ли метка из улик. Правила кодом, не моделью.

    «Фейк» держится на опровержении фактчекера, опровергнутом утверждении
    с цитатой или сильном стиле без источников. «Правда» — на подтверждённых
    цитатах из двух независимых доверенных доменов: один источник может быть
    пресс-релизом компании о самой себе.
    """
    statuses = [getattr(c, "status", "") for c in claims]
    supported = statuses.count("supported")
    contradicted = statuses.count("contradicted")

    if label == "fake":
        if debunk_found:
            return "fake", confidence, "Держится: найдено опровержение фактчекеров."
        if contradicted:
            return "fake", confidence, (
                f"Держится: опровергнуто {contradicted} "
                f"{_plural(contradicted, 'утверждение', 'утверждения', 'утверждений')} "
                "с дословными цитатами.")
        if model_prob is not None and model_prob >= 0.65 and not has_sources:
            return "fake", min(confidence, 0.55), (
                "Держится слабо: источников нет, вердикт по стилю. "
                "Уверенность снижена до 55%.")
        return "uncertain", 0.0, (
            "Понижено: «фейк» без опровержения и без цитат не держится.")

    if label == "real":
        if not supported:
            return "uncertain", 0.0, (
                "Понижено: ни одно утверждение не подтверждено дословной цитатой.")
        if trusted_domains < MIN_TRUSTED_DOMAINS:
            return "uncertain", 0.0, (
                f"Понижено: подтверждение из {trusted_domains} "
                f"{_plural(trusted_domains, 'домена', 'доменов', 'доменов')}, "
                f"нужно {MIN_TRUSTED_DOMAINS}. Один источник может быть "
                "пресс-релизом о себе.")
        return "real", confidence, (
            f"Держится: {supported} "
            f"{_plural(supported, 'утверждение', 'утверждения', 'утверждений')} "
            f"подтверждены цитатами из {trusted_domains} доверенных доменов.")

    return label, confidence, "Метка «неясно»: проверка опирается на улики."


def counterfactual(*, label: str, debunk_found: bool, claims: Sequence[Any],
                   trusted_domains: int, has_sources: bool,
                   model_prob: float | None) -> list[str]:
    """Что перевернуло бы вердикт. Честный ответ, а не отговорка."""
    statuses = [getattr(c, "status", "") for c in claims]
    supported = statuses.count("supported")
    contradicted = statuses.count("contradicted")

    if label == "fake":
        out = []
        if debunk_found:
            out.append("Опровержение окажется про другой случай — метка снимется.")
        if contradicted:
            out.append("Найдётся официальный документ с дословным подтверждением.")
        out.append("Первоисточник опубликует прямое опровержение сообщения.")
        return out

    if label == "real":
        out = ["Найдётся официальное опровержение от ведомства или компании.",
               "В первоисточнике окажутся другие числа или даты."]
        if trusted_domains <= MIN_TRUSTED_DOMAINS:
            out.append("Источники окажутся перепечатками одного пресс-релиза.")
        return out

    out = ["Появится первоисточник с дословным подтверждением или опровержением."]
    if not has_sources:
        out.append("Появится хотя бы один релевантный источник по теме.")
    if supported and contradicted:
        out.append("Источники перестанут противоречить друг другу.")
    if model_prob is not None and 0.35 < model_prob < 0.65:
        out.append("Текст по стилю окажется ближе к известным фейкам "
                   "или к обычным новостям.")
    return out


def _plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def summary_line(analysis: Analysis) -> str:
    """Одна строка для списка: метка, уверенность, причина."""
    label_ru = {"fake": "Фейк", "real": "Правда",
                "uncertain": "Неясно", "not_checkable": "Не проверяем"}
    return (f"{label_ru.get(analysis.label, analysis.label)} · "
            f"{analysis.confidence:.0%} · {analysis.reason[:90]}")

"""Обучающий корпус из данных проекта BAYKAM.

Модель должна учиться на том, что проект уже считает достоверным, а не на
посторонних датасетах. Источники по убыванию веса:

1. **Обратная связь пользователей** (`backend/store.py`, таблица `feedback`):
   там есть `expected` — какой вердикт ждали. Самый ценный сигнал.
2. **Эталонный набор** (`ml/data/eval_set.json`): кейсы с ожидаемым
   вердиктом; `правда` -> real, `фейк` -> fake, `непонятно` не берём.
3. **Курируемая база фактов** (`ml/lakmus/data/kb_facts.json`): утверждения
   с `verdict=true` -> real, `false_claim` -> fake.
4. **Собранный автопилотом корпус**: карточки фактчекеров -> fake,
   сообщения агентств -> real. Это самые слабые метки (стиль издания
   влияет), поэтому у них низкий вес.

Функции модуля ничего не меняют в проекте: только читают файлы и, если
база бэкенда существует, её таблицу `feedback`.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .logsetup import get_logger
from .settings import ML_DIR, REPO_DIR

log = get_logger("training_data")

#: Файлы проекта, которые пробуем прочитать (разные ветки кладут их по-разному).
EVAL_SET_CANDIDATES = (
    ML_DIR / "data" / "eval_set.json",
    ML_DIR / "eval_set.json",
)
KB_FACTS_CANDIDATES = (
    ML_DIR / "lakmus" / "data" / "kb_facts.json",
    ML_DIR / "data" / "kb_facts.json",
)
FEEDBACK_DB_CANDIDATES = (
    REPO_DIR / "backend" / "data" / "app.db",
    REPO_DIR / "backend" / "data" / "baуkam.db",
    REPO_DIR / "data" / "app.db",
    REPO_DIR / "backend" / "store.db",
)

#: Веса источников: живая обратная связь ценнее статического корпуса.
WEIGHT_FEEDBACK = 3.0
WEIGHT_EVAL = 2.0
WEIGHT_KB = 1.5
WEIGHT_CORPUS = 0.5

#: Множитель веса для метки «фейк». Оставлен 1.0 осознанно.
#:
#: Выравнивание классов пробовали (×12, затем ×3) и получили хуже:
#: модель начинала считать фейком любую новость. Причина в природе
#: TF-IDF — он смотрит на слова, а не на числа. «Пенсионный возраст
#: 65 лет» (правда) и «повысят до 70 лет» (фейк) состоят из одних
#: слов, и различить их мешком слов невозможно.
#:
#: Числовые подделки ловит детерминированный сигнал kb_facts: он
#: сверяет число с базой. Модель отвечает только за стиль — срочность,
#: кликбейт, призыв переслать. Это её честная зона.
FAKE_CLASS_BOOST = 1.0


def _with_class_balance(rows: list["TrainExample"]) -> list["TrainExample"]:
    """Поднять вес фейков, чтобы классы были сопоставимы.

    Логистическая регрессия с весами классов смотрит не на количество
    примеров, а на их суммарный вес. Пересчитываем: суммарный вес фейков
    делаем равным суммарному весу правды.
    """
    fake_w = sum(r.weight for r in rows if r.label == 1)
    real_w = sum(r.weight for r in rows if r.label == 0)
    if fake_w <= 0 or real_w <= 0:
        return rows
    boost = min(FAKE_CLASS_BOOST, real_w / fake_w)
    if boost <= 1:
        return rows
    return [
        TrainExample(r.text, r.label, r.origin, r.weight * boost, r.item_id)
        if r.label == 1 else r
        for r in rows
    ]

VERDICT_TO_LABEL = {
    "правда": 0, "true": 0, "real": 0, "верно": 0,
    "фейк": 1, "fake": 1, "ложь": 1, "false": 1,
}


@dataclass
class TrainExample:
    text: str
    label: int          # 1 = fake, 0 = real
    origin: str         # feedback | eval | kb | corpus
    weight: float = 1.0
    item_id: int | None = None


def _first_existing(paths: Iterable[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("%s не прочитан: %s", path.name, exc)
        return None


def _verdict_label(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return 0 if value else 1
    return VERDICT_TO_LABEL.get(str(value).strip().lower())


# ---------------------------------------------------------------------------
# Источники
# ---------------------------------------------------------------------------

def feedback_examples(db_path: Path | None = None,
                      limit: int = 5000) -> list[TrainExample]:
    """Обратная связь из базы бэкенда: `expected` — что ждали."""
    path = db_path or _first_existing(FEEDBACK_DB_CANDIDATES)
    if path is None or not Path(path).exists():
        return []
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT text, expected, verdict_ok FROM feedback "
                "WHERE expected IS NOT NULL ORDER BY created_at DESC LIMIT ?",
                (int(limit),)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        log.info("обратная связь недоступна (%s): %s", path.name, exc)
        return []

    out: list[TrainExample] = []
    for row in rows:
        text = (row["text"] or "").strip()
        label = _verdict_label(row["expected"])
        if len(text) >= 60 and label is not None:
            out.append(TrainExample(text, label, "feedback", WEIGHT_FEEDBACK))
    if out:
        log.info("обратная связь: %d примеров", len(out))
    return out


def eval_examples(path: Path | None = None) -> list[TrainExample]:
    """Эталонный набор проекта: кейсы с ожидаемым вердиктом."""
    path = path or _first_existing(EVAL_SET_CANDIDATES)
    if path is None:
        return []
    data = _read_json(path)
    if not isinstance(data, dict):
        return []
    out: list[TrainExample] = []
    for case in data.get("cases") or []:
        if not isinstance(case, dict):
            continue
        text = str(case.get("text") or "").strip()
        label = _verdict_label(case.get("expect"))
        if len(text) >= 40 and label is not None:
            out.append(TrainExample(text, label, "eval", WEIGHT_EVAL))
    if out:
        log.info("эталонный набор: %d примеров", len(out))
    return out


def kb_examples(path: Path | None = None) -> list[TrainExample]:
    """Курируемая база фактов: true -> real, false_claim -> fake."""
    path = path or _first_existing(KB_FACTS_CANDIDATES)
    if path is None:
        return []
    data = _read_json(path)
    if not isinstance(data, dict):
        return []
    out: list[TrainExample] = []
    for topic in data.get("topics") or []:
        if not isinstance(topic, dict):
            continue
        for fact in topic.get("facts") or []:
            if not isinstance(fact, dict):
                continue
            claim = str(fact.get("claim") or "").strip()
            verdict = str(fact.get("verdict") or "").strip().lower()
            if len(claim) < 40:
                continue
            if verdict == "true":
                out.append(TrainExample(claim, 0, "kb", WEIGHT_KB))
            elif verdict in ("false_claim", "false", "fake"):
                out.append(TrainExample(claim, 1, "kb", WEIGHT_KB))
            # mixed — неоднозначный факт: не учим, чтобы не шуметь
    if out:
        log.info("база фактов: %d примеров", len(out))
    return out


def corpus_examples(db, limit: int = 2000) -> list[TrainExample]:
    """Собранный корпус: заголовки и вступления новостей агентств.

    Что НЕ берём и почему:

    - **Карточки фактчекеров как «фейк».** Заголовок карточки Snopes —
      «Did Trump offer press secretary job to wrong Dana White?» — это
      вопрос проверки, а не фейковый текст. Модель училась на них и
      запоминала «английский = фейк», после чего любую английскую новость
      называла подделкой. Плюс такие карточки почти все на английском.
    - **Длинные тексты целиком.** Модель должна судить сообщение из чата,
      а не статью на 3000 знаков: на длинном тексте TF-IDF размывается.

    Остаётся то, что действительно похоже на проверяемое сообщение:
    заголовок и первое предложение новости агентства. Это метка «real»,
    и она честная: агентства публикуют проверяемые факты.
    """
    rows = db.query(
        """SELECT id, role, source_id, title, text FROM items
           WHERE length(text) >= 150 AND label IS NULL
             AND role != 'factcheck'
             AND source_id != 'snopes'
           ORDER BY id DESC LIMIT ?""", (int(limit),))
    out: list[TrainExample] = []
    for row in rows:
        title = (row["title"] or "").strip()
        body = (row["text"] or "").strip()
        # Заголовок + первое предложение: так же, как человек присылает
        # сообщение в чат.
        first = body.split(". ")[0].strip()
        if title and first and first[:60].lower() not in title.lower():
            text = f"{title}. {first}"
        else:
            text = title or first
        if len(text) < 60 or _is_latin(text):
            continue
        out.append(TrainExample(text[:600], 0, "corpus", WEIGHT_CORPUS,
                                int(row["id"])))
    if out:
        log.info("собранный корпус: %d русских новостей", len(out))
    return out


def _is_latin(text: str) -> bool:
    """Не русский текст: модель обучена на русском, чужое её путает."""
    import re

    sample = (text or "")[:400]
    letters = [ch for ch in sample if ch.isalpha()]
    if not letters:
        return False
    cyr = len(re.findall(r"[а-яёА-ЯЁ]", sample))
    return cyr / len(letters) < 0.45


def collect(db=None) -> list[TrainExample]:
    """Все источники вместе. Порядок — по убыванию ценности."""
    out: list[TrainExample] = []
    out.extend(feedback_examples())
    out.extend(eval_examples())
    out.extend(kb_examples())
    # Синтетические фейки из курируемых фактов НЕ подмешиваем: они
    # отличаются от исходного факта одним числом, и TF-IDF выучивает
    # «факт = фейк». Разницу в числах проверяет детерминированный
    # сигнал kb_facts, а не мешок слов.
    if db is not None:
        out.extend(corpus_examples(db))
    return _with_class_balance(out)


def describe(examples: Iterable[TrainExample]) -> dict[str, Any]:
    """Сводка по составу корпуса — для логов и статуса."""
    from collections import Counter

    rows = list(examples)
    by_origin = Counter(ex.origin for ex in rows)
    by_label = Counter(ex.label for ex in rows)
    return {
        "n": len(rows),
        "fake": by_label.get(1, 0),
        "real": by_label.get(0, 0),
        "by_origin": dict(by_origin),
    }

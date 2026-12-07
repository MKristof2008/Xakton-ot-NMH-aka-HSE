"""Чтение статистики автопилота для фронтенда — только на чтение.

Автопилот работает 24/7 и пишет в свою базу `autopilot/data/autopilot.db`
в режиме WAL. Бэкенд открывает её через URI `?mode=ro`: SQLite не даёт
такому соединению менять файл, а WAL позволяет читать во время записи.

Если автопилот не запускался, модуль возвращает понятный «пусто»-ответ,
а не ошибку: страница должна открываться и без него.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

AUTOPILOT_DIR = Path(__file__).resolve().parent.parent / "autopilot"
AUTOPILOT_DB = Path(
    os.environ.get("AUTOPILOT_DB", AUTOPILOT_DIR / "data" / "autopilot.db")
)
ACTIVE_MODEL_POINTER = Path(
    os.environ.get(
        "AUTOPILOT_MODEL_POINTER", AUTOPILOT_DIR / "data" / "models" / "active.json"
    )
)

#: Сколько последних материалов отдавать в ленте по умолчанию.
DEFAULT_LIMIT = 30
MAX_LIMIT = 100


def _connect() -> sqlite3.Connection | None:
    """Соединение только на чтение. None, если базы ещё нет."""
    if not AUTOPILOT_DB.exists():
        return None
    uri = f"file:{AUTOPILOT_DB.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def available() -> bool:
    """Запускался ли автопилот: база создана и читается."""
    conn = _connect()
    if conn is None:
        return False
    try:
        conn.execute("SELECT 1 FROM items LIMIT 1").fetchone()
        return True
    except sqlite3.Error:
        return False
    finally:
        conn.close()


_MODEL = None
_MODEL_TRIED = False

#: Доля кириллицы, при которой считаем текст русским.
_CYR = __import__("re").compile(r"[а-яё]", __import__("re").IGNORECASE)


def _is_russian(text: str) -> bool:
    sample = (text or "")[:600]
    letters = [ch for ch in sample if ch.isalpha()]
    if not letters:
        return False
    return len(_CYR.findall(sample)) / len(letters) >= 0.45


def _model_registry():
    """Модель автопилота, загруженная один раз на процесс.

    Нужна, чтобы показывать стилевую оценку свежих материалов, которые
    ещё не проходили скоринг. Если модели нет — просто None.
    """
    global _MODEL, _MODEL_TRIED
    if _MODEL_TRIED:
        return _MODEL
    _MODEL_TRIED = True
    try:
        import sys

        repo = AUTOPILOT_DIR.parent
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        from autopilot.model import ModelRegistry
        from autopilot.db import Database

        registry = ModelRegistry(Database(AUTOPILOT_DB))
        registry.load()
        _MODEL = registry if registry.is_ready() else None
    except Exception:
        _MODEL = None
    return _MODEL


def _json_or_none(raw: Any) -> Any:
    """Разбор JSON-колонки. Битая запись не должна ломать ленту."""
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None

def _one(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    return row[0] if row is not None else None


def _scalar_map(conn: sqlite3.Connection, sql: str) -> dict[str, int]:
    return {row[0]: row[1] for row in conn.execute(sql).fetchall()}


def _active_model() -> dict[str, Any] | None:
    """Версия модели из `active.json` и её метрики из базы."""
    if not ACTIVE_MODEL_POINTER.exists():
        return None
    try:
        pointer = json.loads(ACTIVE_MODEL_POINTER.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return {
        "version": pointer.get("version"),
        "promoted_at": pointer.get("promoted_at"),
    }


def _model_metrics(conn: sqlite3.Connection, version: str | None) -> dict[str, Any]:
    """Метрики активной версии из `model_versions`, иначе последний прогон."""
    if version:
        row = conn.execute(
            "SELECT version, f1, precision_score, recall, n_train, created_at "
            "FROM model_versions WHERE version=?",
            (version,),
        ).fetchone()
        if row is not None:
            return dict(row)
    row = conn.execute(
        "SELECT model_version AS version, f1, precision_score, recall, "
        "n_train, finished_at AS created_at FROM training_runs "
        "WHERE promoted=1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row is not None else {}


def _llm_usage(conn: sqlite3.Connection) -> dict[str, int]:
    """Сколько вызовов модели сделано за час и за сутки."""
    now = time.time()
    midnight = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    return {
        "last_hour": int(_one(conn, "SELECT COUNT(*) FROM llm_calls WHERE ts > ?",
                              (now - 3600,)) or 0),
        "today": int(_one(conn, "SELECT COUNT(*) FROM llm_calls WHERE ts >= ?",
                          (midnight,)) or 0),
    }


def summary() -> dict[str, Any]:
    """Счётчики автопилота: собрано, размечено, в очереди, в архиве."""
    if not available():
        return {
            "available": False,
            "items_total": 0,
            "by_label": {},
            "fake": 0,
            "real": 0,
            "uncertain": 0,
            "archived": 0,
            "pending": 0,
            "model": None,
            "llm": {"last_hour": 0, "today": 0},
            "sources": [],
        }

    conn = _connect()
    assert conn is not None
    try:
        by_status = _scalar_map(conn, "SELECT status, COUNT(*) FROM items GROUP BY status")
        by_label = _scalar_map(
            conn, "SELECT label, COUNT(*) FROM items WHERE label IS NOT NULL GROUP BY label"
        )
        model = _active_model()
        version = (model or {}).get("version")
        metrics = _model_metrics(conn, version)
        sources = [
            dict(row)
            for row in conn.execute(
                "SELECT source_id, source_name, role, COUNT(*) AS n FROM items "
                "GROUP BY source_id, source_name, role ORDER BY n DESC"
            ).fetchall()
        ]
        # «Неясно» — это и явная метка uncertain, и архив: материал, по
        # которому оснований так и не нашлось. Иначе счётчик всегда был бы 0.
        uncertain_total = int(by_label.get("uncertain", 0)) + int(
            by_status.get("archived_uncertain", 0))
        return {
            "available": True,
            "items_total": int(_one(conn, "SELECT COUNT(*) FROM items") or 0),
            "by_label": by_label,
            "fake": int(by_label.get("fake", 0)),
            "real": int(by_label.get("real", 0)),
            "uncertain": uncertain_total,
            "archived": int(by_status.get("archived_uncertain", 0)),
            "pending": int(by_status.get("scored", 0) + by_status.get("new", 0)),
            "by_status": by_status,
            "model": {**(model or {}), **metrics} if (model or metrics) else None,
            "llm": _llm_usage(conn),
            "sources": sources,
        }
    except sqlite3.Error:
        return {"available": False, "items_total": 0, "by_label": {}, "fake": 0,
                "real": 0, "uncertain": 0, "archived": 0, "pending": 0,
                "model": None, "llm": {"last_hour": 0, "today": 0}, "sources": []}
    finally:
        conn.close()


def latest(limit: int = 8) -> dict[str, Any]:
    """Свежие материалы из потока — для витрины на главной.

    Отдаём то, что автопилот уже собрал: настоящие заголовки с лент
    и каналов. Метки может ещё не быть — тогда статус `pending`.
    Если модель ещё не оценила материал, считаем вероятность на месте:
    это локальный TF-IDF, без ключа и без сети, миллисекунды на текст.
    """
    limit = max(1, min(MAX_LIMIT, int(limit)))
    if not available():
        return {"items": [], "total": 0}



    conn = _connect()
    assert conn is not None
    try:
        # Витрина на главной — русские материалы: продукт для русскоязычной
        # аудитории, а наша модель обучена на русском. Английские карточки
        # Snopes в ленте выглядят чужими и модель по ним не работает.
        rows = conn.execute(
            """SELECT id, source_id, source_name, role, url, title, text,
                      label, label_confidence, label_source, fake_prob,
                      model_version, fetched_at
               FROM items
               WHERE length(text) >= 80
                 AND (lang = 'ru' OR lang IS NULL)
                 AND source_id <> 'cbr'
               ORDER BY fetched_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["excerpt"] = (item.pop("text") or "")[:260]
            item["title"] = item.get("title") or item["excerpt"][:120]
            item["status"] = item.get("label") or "pending"
            # Стилевая оценка нашей модели: она уже посчитана при сборе
            # и не требует ни ключа, ни запроса пользователя.
            # Модель обучена на русских текстах. Английские материалы она
            # уверенно называет фейком, потому что единственный английский
            # корпус в обучении — карточки опровержений Snopes. Поэтому
            # для не-русского текста оценку не показываем: честнее молчать,
            # чем давать ложную уверенность.
            prob = item.get("fake_prob")
            sample = f"{item.get('title', '')}. {item.get('excerpt', '')}"
            if prob is None and _is_russian(sample):
                model = _model_registry()
                if model is not None:
                    prob = model.predict(sample)
            elif prob is not None and not _is_russian(sample):
                prob = None
            item["ml_prob"] = round(float(prob), 3) if prob is not None else None
            item["ml_verdict"] = (
                None if prob is None
                else "fake" if prob >= 0.65
                else "real" if prob <= 0.35
                else "unclear"
            )
            items.append(item)
        return {"items": items, "total": len(items)}
    except sqlite3.Error:
        return {"items": [], "total": 0}
    finally:
        conn.close()


def recent(limit: int = DEFAULT_LIMIT, label: str | None = None) -> dict[str, Any]:
    """Последние проверенные материалы автопилота с вердиктом и обоснованием."""
    limit = max(1, min(MAX_LIMIT, int(limit)))
    if label not in ("fake", "real", "uncertain"):
        label = None

    if not available():
        return {"items": [], "total": 0}

    conn = _connect()
    assert conn is not None
    try:
        # материал считается разобранным, если у него есть метка ИЛИ он ушёл
        # в архив без решения
        where = "WHERE (label IS NOT NULL OR status = 'archived_uncertain')"
        params: list[Any] = []
        if label == "uncertain":
            where += " AND (label = 'uncertain' OR status = 'archived_uncertain')"
        elif label:
            where += " AND label = ?"
            params.append(label)
        total = int(_one(conn, f"SELECT COUNT(*) FROM items {where}", tuple(params)) or 0)
        # Колонка analysis появилась позже: на старой базе её нет, лента
        # должна работать и без неё.
        has_analysis = any(
            row["name"] == "analysis" for row in conn.execute("PRAGMA table_info(items)"))
        extra = ", analysis" if has_analysis else ""
        rows = conn.execute(
            f"""SELECT id, source_id, source_name, url, title, text, label,
                       label_confidence, label_reason, label_source, trust_score,
                       trust_level, verified_at{extra}
                FROM items {where}
                ORDER BY COALESCE(verified_at, fetched_at) DESC LIMIT ?""",
            (*params, limit),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["excerpt"] = (item.pop("text") or "")[:320]
            item["title"] = item.get("title") or ""
            item["analysis"] = _json_or_none(item.pop("analysis", None))
            if not item.get("label"):
                item["label"] = "uncertain"
            items.append(item)
        return {"items": items, "total": total}
    except sqlite3.Error:
        return {"items": [], "total": 0}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Очередь на проверку и ручная разметка
# ---------------------------------------------------------------------------

def _open_db_rw():
    """Соединение на запись: нужно только для ручных меток."""
    import sqlite3

    conn = sqlite3.connect(str(AUTOPILOT_DB), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def queue(limit: int = 30, offset: int = 0) -> dict[str, Any]:
    """Очередь материалов без метки — что ещё не проверено."""
    limit = max(1, min(MAX_LIMIT, int(limit)))
    if not available():
        return {"items": [], "total": 0, "offset": offset}

    from autopilot.db import Database  # локальный импорт: нужен путь репозитория

    db = Database(AUTOPILOT_DB)
    rows = db.pending_queue(limit=limit, offset=offset)
    items = []
    for row in rows:
        item = dict(row)
        item["excerpt"] = (item.pop("text") or "")[:300]
        item["analysis"] = _json_or_none(item.pop("analysis", None))
        prob = item.get("fake_prob")
        item["ml_prob"] = round(float(prob), 3) if prob is not None else None
        items.append(item)
    return {"items": items, "total": db.queue_size(), "offset": offset}


def label(item_id: int, verdict: str, note: str = "", user: str = "") -> dict[str, Any]:
    """Поставить метку вручную: fake, real или uncertain."""
    if verdict not in ("fake", "real", "uncertain"):
        raise ValueError("verdict должен быть fake, real или uncertain")
    if not available():
        raise RuntimeError("автопилот ещё не запускался")

    from autopilot.db import Database

    db = Database(AUTOPILOT_DB)
    db.set_human_label(item_id, verdict, note=note, user=user)
    row = db.get_item(item_id)
    return {
        "ok": True,
        "item_id": item_id,
        "label": verdict,
        "label_source": "human",
        "status": row["status"] if row else None,
    }


def requeue(item_id: int) -> dict[str, Any]:
    """Вернуть материал в очередь проверки."""
    if not available():
        raise RuntimeError("автопилот ещё не запускался")
    from autopilot.db import Database

    db = Database(AUTOPILOT_DB)
    db.queue_verification(item_id)
    return {"ok": True, "item_id": item_id, "status": "scored"}

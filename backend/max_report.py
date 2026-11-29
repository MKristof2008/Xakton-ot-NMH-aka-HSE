"""Разбор для тарифа «Макс»: что именно проверили и почему.

Собирает то, чего нет в «Плюсе»:

- **По источникам.** Каждый источник даёт свой вердикт: подтверждает,
  опровергает или молчит. Видно, кто именно тянет вердикт вниз или вверх.
- **По утверждениям.** Таблица: утверждение, статус, цитата, ссылка.
- **Активность.** График проверок за две недели: где пик, сколько
  в среднем за день.
- **Биржа.** Живые котировки: курс ЦБ, металлы, крипта — с источником
  и временем снимка. Для утверждений про цены это прямое доказательство.

Ничего не выдумывается: всё считается из сохранённых проверок и живых
источников. Если данных нет — честно `None`, а не ноль.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import store

#: Домены, которые считаем доверенными первоисточниками.
TRUSTED = (
    "cbr.ru", "government.ru", "pravo.gov.ru", "consultant.ru",
    "nalog.gov.ru", "rosstat.gov.ru", "tass.ru", "rbc.ru", "interfax.ru",
    "ria.ru", "kommersant.ru", "vedomosti.ru", "forbes.ru",
)

#: Источники, которые публикуют сатиру.
SATIRE = ("panorama.pub", "fognews.ru", "the-onion.com")


def _domain(url: str) -> str:
    if not url:
        return ""
    host = url.split("//", 1)[-1].split("/", 1)[0].lower()
    return host[4:] if host.startswith("www.") else host


def _source_kind(url: str) -> str:
    host = _domain(url)
    if any(host == d or host.endswith("." + d) for d in SATIRE):
        return "satire"
    if any(host == d or host.endswith("." + d) for d in TRUSTED):
        return "trusted"
    if not host:
        return "unknown"
    return "other"


def source_breakdown(full: dict[str, Any]) -> list[dict[str, Any]]:
    """Каждый источник проверки со своим вкладом.

    Вход — сохранённый `full_json` проверки. Выход — список источников:
    домен, вид (доверенный / сатира / прочий), вердикт по нему и цитата.
    """
    claims = full.get("claims") or []
    by_source: dict[str, dict[str, Any]] = {}

    for claim in claims:
        url = claim.get("source_url") or ""
        title = claim.get("source_title") or ""
        key = _domain(url) or title or "база знаний"
        entry = by_source.setdefault(key, {
            "domain": key,
            "url": url,
            "title": title,
            "kind": _source_kind(url) if url else "knowledge_base",
            "verdicts": [],
            "quotes": 0,
            "claims": 0,
        })
        entry["claims"] += 1
        status = claim.get("status") or ""
        if status:
            entry["verdicts"].append(status)
        if claim.get("quote"):
            entry["quotes"] += 1

    out = []
    for entry in by_source.values():
        verdicts = entry["verdicts"]
        if "contradicted" in verdicts:
            role = "опровергает"
        elif "supported" in verdicts:
            role = "подтверждает"
        elif verdicts:
            role = "уточняет"
        else:
            role = "молчит"
        entry["role"] = role
        entry["weight"] = (
            3 if entry["kind"] == "trusted"
            else 1 if entry["kind"] == "other"
            else 2 if entry["kind"] == "knowledge_base"
            else 0
        )
        del entry["verdicts"]
        out.append(entry)

    out.sort(key=lambda e: (-e["weight"], -e["claims"]))
    return out


def claim_table(full: dict[str, Any]) -> list[dict[str, Any]]:
    """Таблица утверждений: что проверили, чем подтвердили, что делать."""
    rows = []
    for claim in full.get("claims") or []:
        rows.append({
            "text": claim.get("text") or "",
            "status": claim.get("status") or "",
            "explanation": claim.get("explanation") or "",
            "quote": claim.get("quote") or "",
            "source": claim.get("source_title") or "",
            "url": claim.get("source_url") or "",
            "trusted": bool(claim.get("trusted")),
            "action": claim.get("action") or "",
        })
    return rows


def activity(user_id: str, days: int = 14) -> dict[str, Any]:
    """Сколько проверок в день за период — для графика.

    Считаем по всем проверкам пользователя, включая сегодняшние. Дни без
    проверок остаются нулями: график должен показывать паузы, а не
    сжимать их.
    """
    days = max(1, min(90, int(days)))
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).date()

    with store.connect() as conn:
        rows = conn.execute(
            "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS n, "
            "       SUM(CASE WHEN level = 'likely_fake' THEN 1 ELSE 0 END) AS fake "
            "FROM checks WHERE user_id = ? AND created_at >= ? "
            "GROUP BY day ORDER BY day",
            (user_id, since.isoformat()),
        ).fetchall()

    by_day = {r["day"]: (int(r["n"]), int(r["fake"] or 0)) for r in rows}
    series = []
    for offset in range(days):
        day = since + timedelta(days=offset)
        key = day.isoformat()
        total, fake = by_day.get(key, (0, 0))
        series.append({"date": key, "checks": total, "fake": fake})

    totals = [p["checks"] for p in series]
    return {
        "days": days,
        "series": series,
        "total": sum(totals),
        "average": round(sum(totals) / len(totals), 1) if totals else 0,
        "peak": max(totals) if totals else 0,
        "peak_date": series[totals.index(max(totals))]["date"] if totals and max(totals) else None,
    }


def verdict_breakdown(user_id: str) -> dict[str, int]:
    """Распределение вердиктов пользователя: правда / фейк / туман."""
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT verdict, COUNT(*) AS n FROM checks WHERE user_id = ? "
            "GROUP BY verdict", (user_id,),
        ).fetchall()
    return {r["verdict"]: int(r["n"]) for r in rows}


async def market_snapshot() -> Optional[dict[str, Any]]:
    """Живые котировки: ЦБ, металлы, крипта. None, если всё недоступно."""
    try:
        import sys
        from pathlib import Path

        ml_dir = Path(__file__).resolve().parent.parent
        if str(ml_dir) not in sys.path:
            sys.path.insert(0, str(ml_dir))
        from doreposta.market import get_market_snapshot

        snap = await get_market_snapshot()
    except Exception:
        return None

    quotes = []
    for q in snap.quotes.values():
        if not q.ok:
            continue
        quotes.append({
            "symbol": q.symbol,
            "name": q.name,
            "price": q.price,
            "change_24h": round(q.change_24h, 2) if q.change_24h is not None else None,
            "change_7d": round(q.change_7d, 2) if q.change_7d is not None else None,
            "source": q.source,
        })
    if not quotes:
        return None
    return {
        "quotes": quotes,
        "fetched_at": datetime.fromtimestamp(snap.fetched_at, timezone.utc).isoformat(),
        "errors": snap.errors[:3],
    }


def market_claims(full: dict[str, Any], snapshot: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Утверждения про цены: сравнили с живой котировкой или нет.

    Если в проверке есть утверждение про валюту, металл или крипту —
    показываем текущее значение рядом: это прямое доказательство.
    """
    if not snapshot:
        return []
    text = json.dumps(full, ensure_ascii=False).lower()
    hits: list[dict[str, Any]] = []
    markers = {
        "USD": ("доллар", "usd"),
        "EUR": ("евро", "eur"),
        "CNY": ("юань", "юан"),
        "BTC": ("биткоин", "bitcoin", "btc"),
        "ETH": ("эфириум", "ethereum", "eth"),
        "XAU": ("золото", "gold"),
        "XAG": ("серебро", "silver"),
    }
    for quote in snapshot["quotes"]:
        keys = markers.get(quote["symbol"], ())
        if any(k in text for k in keys):
            hits.append(quote)
    return hits


async def max_breakdown(full: dict[str, Any], user_id: str,
                        days: int = 14) -> dict[str, Any]:
    """Полный разбор для «Макса»: источники, утверждения, активность, биржа."""
    snapshot = await market_snapshot()
    return {
        "sources": source_breakdown(full),
        "claims": claim_table(full),
        "activity": activity(user_id, days=days),
        "verdicts": verdict_breakdown(user_id),
        "market": snapshot,
        "market_hits": market_claims(full, snapshot),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

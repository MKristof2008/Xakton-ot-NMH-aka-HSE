"""Сигнал рынка: утверждение про цену сверяется с живой котировкой.

Работает только для тем, где рынок — доказательство: криптовалюта, акции,
валюта. «Биткоин рухнул на 40%» проверяется не пересказом новости, а
фактическим изменением цены за сутки и неделю.

Почему отдельный сигнал, а не часть общего поиска: у рынка другой
источник истины. Агентство может ошибиться в цифре, а котировка —
это факт на момент запроса. Поэтому сигнал честно говорит, за какой
период данные и с какого источника.

Если в утверждении цены нет — сигнал возвращает `unavailable` и не
влияет на вердикт.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from .base import BaseSignal, make_result
from ..schemas import Stage, Verdict

#: Слова, по которым видно, что речь о цене.
_PRICE_WORDS = re.compile(
    r"(цена|стоимост|курс|котиров|рухнул|вырос|упал|подорожал|подешевел|"
    r"процент|капитализац|доллар|руб|usd|btc|eth)",
    re.IGNORECASE,
)

#: Символы котировок, которые знает наш источник.
_SYMBOLS = {
    "BTC": ("биткоин", "bitcoin", "btc"),
    "ETH": ("эфириум", "ethereum", "eth"),
    "TON": ("toncoin", "тонкоин", "ton"),
    "USD": ("доллар", "usd"),
    "EUR": ("евро", "eur"),
    "CNY": ("юань", "cny"),
    "XAU": ("золото", "gold", "xau"),
    "XAG": ("серебро", "silver", "xag"),
}

#: Допуск, при котором «цена совпала» с утверждением.
_TOLERANCE_PCT = 3.0


def _mentioned_symbols(text: str) -> list[str]:
    low = (text or "").lower().replace("ё", "е")
    out = []
    for symbol, keys in _SYMBOLS.items():
        if any(k in low for k in keys):
            out.append(symbol)
    return out


def _claimed_percent(text: str) -> Optional[float]:
    """Процент изменения из утверждения: «рухнул на 40%» → 40."""
    match = re.search(r"(\d{1,3}(?:[.,]\d+)?)\s*%", text or "")
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return None


async def _quote_for(symbol: str) -> Optional[dict[str, Any]]:
    """Котировка по символу из общего снимка рынка проекта."""
    try:
        import sys
        from pathlib import Path

        ml_dir = Path(__file__).resolve().parents[2]
        if str(ml_dir) not in sys.path:
            sys.path.insert(0, str(ml_dir))
        from doreposta.market import get_market_snapshot

        snapshot = await get_market_snapshot()
    except Exception:
        return None

    quote = snapshot.get(symbol)
    if quote is None or not quote.ok:
        return None
    return {
        "symbol": quote.symbol,
        "name": quote.name,
        "price": quote.price,
        "change_24h": quote.change_24h,
        "change_7d": quote.change_7d,
        "source": quote.source,
    }


class MarketSignal(BaseSignal):
    """Живая котировка против утверждения о цене."""

    id = "market"
    name = "Рыночные данные"
    stage = Stage.sources
    timeout_s = 12.0

    async def run(self, ctx) -> Any:
        text = (ctx.text or "").strip()
        if not text:
            return self.unavailable("Нет текста для сверки с рынком.")

        symbols = _mentioned_symbols(text)
        if not symbols:
            return self.unavailable("В утверждении нет цены или актива — рынок не нужен.")

        quote = await _quote_for(symbols[0])
        if quote is None:
            return self.unavailable("Котировка сейчас не получена — источник рынка не ответил.")

        claimed = _claimed_percent(text)
        details: dict[str, Any] = {
            "symbol": quote["symbol"],
            "name": quote["name"],
            "price": quote["price"],
            "change_24h": quote.get("change_24h"),
            "change_7d": quote.get("change_7d"),
            "source": quote.get("source"),
        }

        if claimed is None:
            return make_result(
                self, Verdict.neutral, strength=0.3, reliability=0.7,
                summary=(
                    f"{quote['name']}: {quote['price']:,.0f} на момент проверки "
                    f"({quote.get('source', 'рынок')}). В утверждении нет "
                    "процента изменения — сверять нечего."
                ).replace(",", " "),
                details=details,
            )

        # Сверяем заявленный процент с фактическим движением.
        actual = quote.get("change_24h")
        period = "за сутки"
        if actual is None:
            actual = quote.get("change_7d")
            period = "за неделю"
        if actual is None:
            return make_result(
                self, Verdict.neutral, strength=0.3, reliability=0.6,
                summary=f"{quote['name']}: движение цены неизвестно, котировка есть.",
                details=details,
            )

        delta = abs(abs(actual) - claimed)
        details["claimed_pct"] = claimed
        details["actual_pct"] = actual
        details["period"] = period

        if delta <= _TOLERANCE_PCT:
            return make_result(
                self, Verdict.supports_real, strength=0.8, reliability=0.9,
                summary=(
                    f"Рынок подтверждает: {quote['name']} {period} "
                    f"{actual:+.1f}%, в утверждении {claimed:g}%."
                ),
                details=details,
            )

        return make_result(
            self, Verdict.supports_fake, strength=0.85, reliability=0.9,
            summary=(
                f"Рынок не подтверждает: {quote['name']} {period} "
                f"{actual:+.1f}%, а в утверждении {claimed:g}%. "
                "Это расхождение с фактической котировкой."
            ),
            details=details,
        )

"""Сигнал нашей собственной ML-модели: стилевая оценка текста.

Это единственный сигнал, который «думает» локально: обученная на данных
проекта модель (TF-IDF + логистическая регрессия) оценивает вероятность
фейка без сети и без ключа.

Важно про надёжность: модель ловит **стиль**, а не факты. «СРОЧНО!
Перешли всем!» она узнаёт уверенно, а правдивую новость в необычной
форме может назвать подозрительной. Поэтому сигнал даётся с надёжностью
0.55 — он двигает вердикт, но не перевешивает проверку по источникам.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional

from .base import BaseSignal, make_result
from ..schemas import Stage, Verdict

#: Надёжность стилевой оценки. Ниже, чем у проверки по источникам:
#: стиль — это подсказка, а не доказательство.
MODEL_RELIABILITY = 0.55

#: Пороги, при которых сигнал говорит «фейк» или «правда».
#:
#: Порог 0.65 подобран так, чтобы модель молчала, когда не уверена.
#: Пробовали 0.32 (найден перебором на эталонном наборе) — на нём
#: модель верно различает больше размеченных кейсов, но начинает
#: называть фейком обычные новости: «вчера в Крыму видели уток» →
#: «фейк». Ложный «фейк» хуже честного «Туман»: он подрывает доверие
#: ко всей проверке.
FAKE_THRESHOLD = 0.65
REAL_THRESHOLD = 0.30

_REGISTRY = None
_REGISTRY_TRIED = False


def _registry():
    """Модель автопилота, загруженная один раз на процесс."""
    global _REGISTRY, _REGISTRY_TRIED
    if _REGISTRY_TRIED:
        return _REGISTRY
    _REGISTRY_TRIED = True
    try:
        repo = Path(__file__).resolve().parents[3]
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        from autopilot.db import Database
        from autopilot.model import ModelRegistry
        from autopilot.settings import DB_PATH

        registry = ModelRegistry(Database(DB_PATH))
        registry.load()
        _REGISTRY = registry if registry.is_ready() else None
    except Exception:
        _REGISTRY = None
    return _REGISTRY


class LocalModelSignal(BaseSignal):
    """Стилевая вероятность фейка от нашей модели."""

    id = "local_model"
    name = "Наша ML-модель"
    stage = Stage.artifacts
    timeout_s = 3.0

    async def run(self, ctx) -> Any:
        text = (ctx.text or "").strip()
        if len(text) < 40:
            return self.unavailable("Текст слишком короткий для стилевой оценки.")

        registry = _registry()
        if registry is None:
            return self.unavailable("Локальная модель ещё не обучена.")

        prob: Optional[float] = registry.predict(text)
        if prob is None:
            return self.unavailable("Модель не смогла оценить текст.")

        details: dict[str, Any] = {
            "fake_probability": round(prob, 3),
            "model_version": registry.version,
            "threshold_fake": FAKE_THRESHOLD,
            "threshold_real": REAL_THRESHOLD,
        }

        if prob >= FAKE_THRESHOLD:
            return make_result(
                self, Verdict.supports_fake,
                strength=min(0.9, prob), reliability=MODEL_RELIABILITY,
                summary=(
                    f"Наша модель оценивает текст как фейковый с вероятностью "
                    f"{prob:.0%}. Это оценка стиля по обученному корпусу, "
                    "а не проверка фактов."
                ),
                details=details,
            )

        if prob <= REAL_THRESHOLD:
            return make_result(
                self, Verdict.supports_real,
                strength=min(0.9, 1 - prob), reliability=MODEL_RELIABILITY,
                summary=(
                    f"Наша модель оценивает текст как правдоподобный с "
                    f"вероятностью {1 - prob:.0%}. Стиль похож на обычную "
                    "новость, но факты это не подтверждает."
                ),
                details=details,
            )

        return make_result(
            self, Verdict.neutral, strength=0.3, reliability=MODEL_RELIABILITY,
            summary=(
                f"Наша модель не уверена: вероятность фейка {prob:.0%}. "
                "Стиль не даёт однозначного сигнала."
            ),
            details=details,
        )

"""Вектор стилевых признаков для модели.

Вынесен отдельным модулем: класс, объявленный внутри функции, не
сериализуется через joblib, и модель не сохраняется на диск.
"""

from __future__ import annotations

from sklearn.base import BaseEstimator, TransformerMixin

from .style_features import FEATURES, analyse


class StyleFeatures(BaseEstimator, TransformerMixin):
    """Вектор стилевых признаков: частота каждого плюс общая оценка."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        rows = []
        for text in X:
            result = analyse(text)
            row = [float(result.hits.get(name, 0)) for name, _, _ in FEATURES]
            row.append(result.probability)
            row.append(float(len(result.strong)))
            rows.append(row)
        return rows

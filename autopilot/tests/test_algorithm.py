"""Самопроверка метки: следует ли вердикт из улик.

Главное правило продукта: «фейк» и «правда» ставятся только при внешнем
основании. Эти тесты держат границу, чтобы модель не могла назвать фейк
правдой и наоборот.
"""

from __future__ import annotations

from autopilot.algorithm import counterfactual, self_check


class _Claim:
    def __init__(self, status: str) -> None:
        self.status = status


def test_fake_with_debunk_holds():
    label, conf, text = self_check(
        label="fake", confidence=0.9, debunk_found=True, claims=[],
        trusted_domains=0, model_prob=None, has_sources=True)
    assert (label, conf) == ("fake", 0.9)
    assert "опровержение" in text


def test_fake_without_evidence_is_demoted():
    label, conf, text = self_check(
        label="fake", confidence=0.8, debunk_found=False, claims=[],
        trusted_domains=0, model_prob=None, has_sources=False)
    assert (label, conf) == ("uncertain", 0.0)
    assert "Понижено" in text


def test_fake_by_style_alone_is_capped():
    label, conf, _ = self_check(
        label="fake", confidence=0.9, debunk_found=False, claims=[],
        trusted_domains=0, model_prob=0.9, has_sources=False)
    assert label == "fake" and conf <= 0.55


def test_real_requires_verbatim_support():
    label, conf, _ = self_check(
        label="real", confidence=0.8, debunk_found=False, claims=[],
        trusted_domains=3, model_prob=None, has_sources=True)
    assert (label, conf) == ("uncertain", 0.0)


def test_real_requires_two_trusted_domains():
    claims = [_Claim("supported")]
    label, conf, text = self_check(
        label="real", confidence=0.8, debunk_found=False, claims=claims,
        trusted_domains=1, model_prob=None, has_sources=True)
    assert (label, conf) == ("uncertain", 0.0)
    assert "нужно 2" in text

    label, conf, _ = self_check(
        label="real", confidence=0.8, debunk_found=False, claims=claims,
        trusted_domains=2, model_prob=None, has_sources=True)
    assert (label, conf) == ("real", 0.8)


def test_uncertain_passes_through():
    label, conf, text = self_check(
        label="uncertain", confidence=0.0, debunk_found=False, claims=[],
        trusted_domains=0, model_prob=0.5, has_sources=True)
    assert (label, conf) == ("uncertain", 0.0)
    assert "улики" in text


def test_counterfactual_names_what_flips_the_verdict():
    real = counterfactual(label="real", debunk_found=False, claims=[],
                          trusted_domains=1, has_sources=True, model_prob=None)
    assert any("опровержение" in line for line in real)

    fake = counterfactual(label="fake", debunk_found=True, claims=[],
                          trusted_domains=0, has_sources=True, model_prob=None)
    assert fake

    fog = counterfactual(label="uncertain", debunk_found=False, claims=[],
                         trusted_domains=0, has_sources=False, model_prob=0.5)
    assert any("источник" in line for line in fog)

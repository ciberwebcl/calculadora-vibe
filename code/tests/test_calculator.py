"""Pruebas del motor de cálculo. Ejecutar con: pytest -q"""

from __future__ import annotations

import math

import pytest

from app.calculator import CalculatorError, evaluate, normalize


# --------------------------------------------------------------------------- #
# Aritmética básica
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "expression, expected",
    [
        ("1+1", 2),
        ("2*3+4", 10),
        ("(12+8)*3/2", 30),
        ("2^10", 1024),
        ("7/2", 3.5),
        ("50%", 0.5),
        ("200*15%", 30),
        ("-5+2", -3),
        ("0.1+0.2", 0.3),
        ("2(3+4)", 14),
        ("3pi", 3 * math.pi),
    ],
)
def test_basic_arithmetic(expression: str, expected: float) -> None:
    result = evaluate(expression)
    assert result.result == pytest.approx(expected, rel=1e-9)


def test_float_noise_is_cleaned() -> None:
    assert evaluate("0.1+0.2").result_text == "0.3"


# --------------------------------------------------------------------------- #
# Funciones científicas
# --------------------------------------------------------------------------- #


def test_trig_degrees() -> None:
    assert evaluate("sin(30)").result == pytest.approx(0.5)
    assert evaluate("cos(60)").result == pytest.approx(0.5)
    assert evaluate("tan(45)").result == pytest.approx(1.0, rel=1e-9)


def test_trig_radians() -> None:
    assert evaluate("sin(pi/2)", angle="rad").result == pytest.approx(1.0)
    assert evaluate("asin(1)", angle="deg").result == pytest.approx(90.0)


def test_logs_and_roots() -> None:
    assert evaluate("ln(e)").result == pytest.approx(1.0)
    assert evaluate("log(1000)").result == pytest.approx(3.0)
    assert evaluate("log2(8)").result == pytest.approx(3.0)
    assert evaluate("sqrt(81)").result == pytest.approx(9.0)
    assert evaluate("cbrt(-27)").result == pytest.approx(-3.0)
    assert evaluate("mod(10, 3)").result == pytest.approx(1.0)


def test_factorial_postfix() -> None:
    assert evaluate("5!").result == pytest.approx(120)
    assert evaluate("(3+2)!").result == pytest.approx(120)
    assert evaluate("2^3!").result == pytest.approx(64)


def test_ans_constant() -> None:
    assert evaluate("ans*2", ans=21).result == pytest.approx(42)


def test_unicode_symbols() -> None:
    assert evaluate("6×7").result == pytest.approx(42)
    assert evaluate("84÷2").result == pytest.approx(42)
    assert evaluate("√16").result == pytest.approx(4)
    assert evaluate("2π").result == pytest.approx(2 * math.pi)


# --------------------------------------------------------------------------- #
# Errores controlados
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "expression, code",
    [
        ("1/0", "division_by_zero"),
        ("sqrt(-4)", "domain"),
        ("ln(0)", "domain"),
        ("asin(2)", "domain"),
        ("", "empty_expression"),
        ("1+", "syntax"),
        ("2**", "syntax"),
        ("factorial(-3)", "domain"),
        ("nope(2)", "unknown_function"),
        ("9^9999", "overflow"),
    ],
)
def test_errors(expression: str, code: str) -> None:
    with pytest.raises(CalculatorError) as excinfo:
        evaluate(expression)
    assert excinfo.value.code == code


def test_rejects_code_execution() -> None:
    for payload in (
        "__import__('os').system('echo hacked')",
        "open('/etc/passwd').read()",
        "[1,2,3]",
        "lambda: 1",
        "1 if 2 else 3",
        "(1).__class__",
    ):
        with pytest.raises(CalculatorError):
            evaluate(payload)


def test_length_limit() -> None:
    with pytest.raises(CalculatorError) as excinfo:
        evaluate("1+" * 400 + "1")
    assert excinfo.value.code == "too_long"


# --------------------------------------------------------------------------- #
# Normalización
# --------------------------------------------------------------------------- #


def test_normalize_implicit_multiplication() -> None:
    assert normalize("2(3)") == "2*(3)"
    assert normalize("2pi") == "2*pi"
    assert normalize("2sqrt(9)") == "2*sqrt(9)"


def test_normalize_power() -> None:
    assert normalize("2^3") == "2**3"


def test_scientific_notation_survives() -> None:
    assert normalize("1e-3") == "1e-3"

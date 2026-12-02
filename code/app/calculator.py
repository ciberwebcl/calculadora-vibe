"""Motor de cálculo seguro para la API.

No usa ``eval``: parsea la expresión con ``ast`` y recorre un árbol de nodos
permitidos. Cualquier nodo, nombre o atributo fuera de la lista blanca se
rechaza con un mensaje en español.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass
from typing import Callable

MAX_EXPRESSION_LENGTH = 512
MAX_NODES = 256
MAX_RESULT = 1e308


class CalculatorError(ValueError):
    """Error de entrada controlado, apto para devolver al cliente."""

    def __init__(self, message: str, code: str = "invalid_expression") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class Evaluation:
    expression: str
    normalized: str
    result: float
    result_text: str
    angle: str


# --------------------------------------------------------------------------- #
# Normalización de la notación que produce la interfaz
# --------------------------------------------------------------------------- #

_REPLACEMENTS = (
    ("×", "*"),
    ("·", "*"),
    ("÷", "/"),
    ("−", "-"),
    ("–", "-"),
    ("—", "-"),
    ("√", "sqrt"),
    ("π", "pi"),
    ("τ", "tau"),
    ("^", "**"),
    ("ANS", "ans"),
    ("ans", "ans"),
    ("%", "/100"),
)

_CONSTANTS = {"pi", "e", "tau", "ans"}
_FUNCTIONS = {
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sqrt", "cbrt", "ln", "log", "log2", "exp",
    "abs", "factorial", "round", "floor", "ceil", "sign", "mod",
}

_TOKEN_RE = re.compile(
    r"\*\*|//|[0-9]+\.?[0-9]*(?:[eE][+-]?[0-9]+)?|\.[0-9]+|[A-Za-z_][A-Za-z_0-9]*|\S"
)


def _insert_implicit_multiplication(expr: str) -> str:
    """Inserta ``*`` donde la matemática lo sobreentiende.

    ``2pi`` -> ``2*pi``, ``3(4)`` -> ``3*(4)``, ``(2)(3)`` -> ``(2)*(3)``,
    ``2sin(1)`` -> ``2*sin(1)``. No toca los nombres de función: ``sin(2)``
    queda igual.
    """

    tokens = _TOKEN_RE.findall(expr)
    out: list[str] = []
    prev: str | None = None

    for token in tokens:
        if prev is not None:
            prev_ends_operand = prev[-1].isdigit() or prev == ")" or prev in _CONSTANTS
            token_starts_operand = token[0].isalnum() or token[0] in "(."
            if prev_ends_operand and token_starts_operand:
                is_function_call = prev in _FUNCTIONS and token == "("
                if not is_function_call:
                    out.append("*")
        out.append(token)
        prev = token

    return "".join(out)


def _replace_postfix_factorial(expr: str) -> str:
    """Convierte ``5!``, ``(2+3)!`` o ``pi!`` en ``factorial(...)``."""

    while True:
        idx = expr.find("!")
        if idx == -1:
            return expr

        i = idx - 1
        while i >= 0 and expr[i] == " ":
            i -= 1
        if i < 0:
            raise CalculatorError("El factorial necesita un número antes del «!».", "syntax")

        if expr[i] == ")":
            depth = 0
            j = i
            while j >= 0:
                if expr[j] == ")":
                    depth += 1
                elif expr[j] == "(":
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            if j < 0 or depth != 0:
                raise CalculatorError("Paréntesis desbalanceados.", "syntax")
            start = j
            # incluye el nombre de la función si lo hay: sin(1)!
            k = j - 1
            while k >= 0 and (expr[k].isalnum() or expr[k] == "_"):
                k -= 1
            if k + 1 < j:
                start = k + 1
        else:
            end = i
            while i >= 0 and (expr[i].isdigit() or expr[i] == "."):
                i -= 1
            if i == end:
                # no es un número: puede ser una constante (pi!, e!)
                j = end
                while j >= 0 and (expr[j].isalnum() or expr[j] == "_"):
                    j -= 1
                token = expr[j + 1 : end + 1]
                if token not in _CONSTANTS:
                    raise CalculatorError("El factorial necesita un número antes del «!».", "syntax")
                start = j + 1
            else:
                start = i + 1

        expr = expr[:start] + "factorial(" + expr[start:idx] + ")" + expr[idx + 1 :]


def normalize(expression: str) -> str:
    """Lleva la notación de la UI a Python válido y predecible."""

    if not isinstance(expression, str):
        raise CalculatorError("La expresión debe ser texto.", "invalid_expression")

    expr = expression.strip()
    if not expr:
        raise CalculatorError("Escribe una operación para calcular.", "empty_expression")
    if len(expr) > MAX_EXPRESSION_LENGTH:
        raise CalculatorError("La expresión es demasiado larga.", "too_long")

    # raíz con símbolo: √16 -> sqrt(16)
    expr = re.sub(r"√\s*([0-9]+(?:\.[0-9]+)?)", r"sqrt(\1)", expr)
    expr = expr.replace("√(", "sqrt(").replace("√", "sqrt(")

    for source, target in _REPLACEMENTS:
        expr = expr.replace(source, target)

    # porcentaje: 50% -> 50/100 y 10%3 -> 10/100*3
    expr = re.sub(r"%(?=[0-9(.])", "/100*", expr)
    expr = expr.replace("%", "/100")

    expr = _insert_implicit_multiplication(expr)
    expr = _replace_postfix_factorial(expr)
    return expr


# --------------------------------------------------------------------------- #
# Evaluación
# --------------------------------------------------------------------------- #


def _factorial(n: float) -> float:
    if n < 0 or n != int(n):
        raise CalculatorError("El factorial solo admite enteros no negativos.", "domain")
    if n > 170:
        raise CalculatorError("El factorial es demasiado grande para calcularlo.", "overflow")
    return float(math.factorial(int(n)))


def _ln(x: float) -> float:
    if x <= 0:
        raise CalculatorError("El logaritmo solo existe para números positivos.", "domain")
    return math.log(x)


def _log10(x: float) -> float:
    if x <= 0:
        raise CalculatorError("El logaritmo solo existe para números positivos.", "domain")
    return math.log10(x)


def _log2(x: float) -> float:
    if x <= 0:
        raise CalculatorError("El logaritmo solo existe para números positivos.", "domain")
    return math.log2(x)


def _sqrt(x: float) -> float:
    if x < 0:
        raise CalculatorError("No existe raíz cuadrada real de un número negativo.", "domain")
    return math.sqrt(x)


def _asin(x: float) -> float:
    if x < -1 or x > 1:
        raise CalculatorError("El arcoseno solo admite valores entre -1 y 1.", "domain")
    return math.asin(x)


def _acos(x: float) -> float:
    if x < -1 or x > 1:
        raise CalculatorError("El arcocoseno solo admite valores entre -1 y 1.", "domain")
    return math.acos(x)


def _div(a: float, b: float) -> float:
    if b == 0:
        raise CalculatorError("No se puede dividir por cero.", "division_by_zero")
    return a / b


def _mod(a: float, b: float) -> float:
    if b == 0:
        raise CalculatorError("No se puede dividir por cero.", "division_by_zero")
    return math.fmod(a, b)


_FUNCS: dict[str, Callable[..., float]] = {
    "sqrt": _sqrt,
    "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x),
    "ln": _ln,
    "log": _log10,
    "log2": _log2,
    "exp": math.exp,
    "abs": abs,
    "factorial": _factorial,
    "round": round,
    "floor": math.floor,
    "ceil": math.ceil,
    "sign": lambda x: (x > 0) - (x < 0),
    "mod": _mod,
}

_TRIG: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
}
_INV_TRIG: dict[str, Callable[[float], float]] = {
    "asin": _asin,
    "acos": _acos,
    "atan": math.atan,
}


class _Evaluator:
    def __init__(self, angle: str, ans: float) -> None:
        self.angle = angle
        self.ans = ans
        self.nodes = 0
        self.depth = 0

    # -- utilidades ------------------------------------------------------- #
    def _to_radians(self, value: float) -> float:
        return math.radians(value) if self.angle == "deg" else value

    def _from_radians(self, value: float) -> float:
        return math.degrees(value) if self.angle == "deg" else value

    def _call(self, name: str, args: list[float]) -> float:
        if name in _TRIG:
            if len(args) != 1:
                raise CalculatorError(f"{name}() espera un argumento.", "syntax")
            return _TRIG[name](self._to_radians(args[0]))
        if name in _INV_TRIG:
            if len(args) != 1:
                raise CalculatorError(f"{name}() espera un argumento.", "syntax")
            return self._from_radians(_INV_TRIG[name](args[0]))
        func = _FUNCS.get(name)
        if func is None:
            raise CalculatorError(f"Función desconocida: {name}.", "unknown_function")
        return func(*args)

    # -- recorrido -------------------------------------------------------- #
    def visit(self, node: ast.AST) -> float:
        self.nodes += 1
        self.depth += 1
        if self.nodes > MAX_NODES:
            raise CalculatorError("La expresión tiene demasiados elementos.", "too_complex")
        if self.depth > 32:
            raise CalculatorError("La expresión está demasiado anidada.", "too_complex")
        try:
            return self._visit(node)
        finally:
            self.depth -= 1

    def _visit(self, node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return self.visit(node.body)

        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise CalculatorError("Solo se permiten números.", "invalid_expression")
            return float(node.value)

        if isinstance(node, ast.Name):
            if node.id == "pi":
                return math.pi
            if node.id == "e":
                return math.e
            if node.id == "tau":
                return math.tau
            if node.id == "ans":
                return self.ans
            raise CalculatorError(f"Nombre no permitido: {node.id}.", "unknown_name")

        if isinstance(node, ast.UnaryOp):
            operand = self.visit(node.operand)
            if isinstance(node.op, ast.USub):
                return -operand
            if isinstance(node.op, ast.UAdd):
                return +operand
            raise CalculatorError("Operador unario no permitido.", "syntax")

        if isinstance(node, ast.BinOp):
            left = self.visit(node.left)
            right = self.visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return _div(left, right)
            if isinstance(node.op, ast.FloorDiv):
                return _div(float(math.floor(_div(left, right))), 1.0)
            if isinstance(node.op, ast.Mod):
                return _mod(left, right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > 1000:
                    raise CalculatorError("Exponente demasiado grande.", "overflow")
                if left == 0 and right < 0:
                    raise CalculatorError("No se puede dividir por cero.", "division_by_zero")
                base = abs(left)
                if base not in (0.0, 1.0) and abs(right) * math.log10(base) > 308:
                    raise CalculatorError("El resultado es demasiado grande.", "overflow")
                return left ** right
            raise CalculatorError("Operador no permitido.", "syntax")

        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise CalculatorError("Llamada no permitida.", "syntax")
            name = node.func.id
            if name not in _FUNCS and name not in _TRIG and name not in _INV_TRIG:
                raise CalculatorError(f"Función desconocida: {name}.", "unknown_function")
            if node.keywords:
                raise CalculatorError("No se permiten argumentos con nombre.", "syntax")
            args = [self.visit(arg) for arg in node.args]
            return self._call(name, args)

        raise CalculatorError("La expresión contiene algo que no sé calcular.", "syntax")


def _format_result(value: float) -> str:
    if value == 0:
        return "0"
    if abs(value) >= 1e15 or abs(value) < 1e-9:
        return f"{value:.10g}"
    text = f"{value:.12g}"
    return text


def evaluate(expression: str, angle: str = "deg", ans: float = 0.0) -> Evaluation:
    if angle not in {"deg", "rad"}:
        raise CalculatorError("El modo angular debe ser «deg» o «rad».", "invalid_angle")

    normalized = normalize(expression)
    try:
        parsed = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise CalculatorError("Revisa la expresión: hay un error de sintaxis.", "syntax") from exc

    evaluator = _Evaluator(angle, ans)
    try:
        result = evaluator.visit(parsed)
    except CalculatorError:
        raise
    except ZeroDivisionError as exc:
        raise CalculatorError("No se puede dividir por cero.", "division_by_zero") from exc
    except OverflowError as exc:
        raise CalculatorError("El resultado es demasiado grande.", "overflow") from exc
    except ValueError as exc:
        raise CalculatorError("El valor está fuera del dominio de la función.", "domain") from exc

    if isinstance(result, complex) or not math.isfinite(result):
        raise CalculatorError("El resultado no es un número real finito.", "domain")
    if abs(result) > MAX_RESULT:
        raise CalculatorError("El resultado es demasiado grande.", "overflow")

    # limpia el ruido binario típico (0.30000000000000004 -> 0.3)
    result = float(f"{result:.12g}")
    return Evaluation(
        expression=expression.strip(),
        normalized=normalized,
        result=result,
        result_text=_format_result(result),
        angle=angle,
    )

"""API FastAPI de la calculadora.

Expone el motor de cálculo como API REST y sirve la interfaz web.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .calculator import CalculatorError, evaluate

APP_VERSION = "1.0.0"
STARTED_AT = time.time()
STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="Calculadora Vibe API",
    description=(
        "API de cálculo seguro con motor AST. Sin `eval`, sin ejecución de código: "
        "solo números, operadores y funciones de la lista blanca."
    ),
    version=APP_VERSION,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

_history: deque[dict] = deque(maxlen=50)
_counters = {"evaluations": 0, "errors": 0}


# --------------------------------------------------------------------------- #
# Modelos
# --------------------------------------------------------------------------- #


class EvaluateRequest(BaseModel):
    expression: str = Field(..., min_length=1, max_length=512, examples=["(12+8)*3/2"])
    angle: Literal["deg", "rad"] = "deg"
    ans: float = Field(0.0, description="Valor previo para usar la constante ans")


class EvaluateResponse(BaseModel):
    expression: str
    normalized: str
    result: float
    result_text: str
    angle: str
    elapsed_ms: float


class HistoryItem(BaseModel):
    expression: str
    result_text: str
    result: float
    angle: str
    created_at: str


class HealthResponse(BaseModel):
    status: str
    version: str
    uptime_seconds: float
    evaluations: int


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #


def _client_id(request: Request) -> str:
    """Identificador efímero y anónimo para no mezclar historiales."""

    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "")
    salt = os.environ.get("HISTORY_SALT", "calculadora-vibe")
    return hashlib.sha256(f"{salt}:{ip}".encode()).hexdigest()[:12]


@app.get("/api/v1/health", response_model=HealthResponse, tags=["sistema"])
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        uptime_seconds=round(time.time() - STARTED_AT, 2),
        evaluations=_counters["evaluations"],
    )


@app.get("/api/v1/constants", tags=["cálculo"])
def constants() -> dict:
    return {
        "pi": 3.141592653589793,
        "e": 2.718281828459045,
        "tau": 6.283185307179586,
        "functions": [
            "sin", "cos", "tan", "asin", "acos", "atan",
            "sqrt", "cbrt", "ln", "log", "log2", "exp",
            "abs", "factorial", "round", "floor", "ceil", "sign",
        ],
    }


@app.post(
    "/api/v1/evaluate",
    response_model=EvaluateResponse,
    tags=["cálculo"],
    responses={400: {"description": "Expresión inválida"}},
)
def evaluate_endpoint(payload: EvaluateRequest, request: Request) -> EvaluateResponse:
    started = time.perf_counter()
    try:
        evaluation = evaluate(payload.expression, payload.angle, payload.ans)
    except CalculatorError as exc:
        _counters["errors"] += 1
        raise HTTPException(
            status_code=400,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    elapsed = round((time.perf_counter() - started) * 1000, 3)
    _counters["evaluations"] += 1
    _history.appendleft(
        {
            "id": f"{_counters['evaluations']}-{int(time.time() * 1000)}",
            "client": _client_id(request),
            "expression": evaluation.expression,
            "result": evaluation.result,
            "result_text": evaluation.result_text,
            "angle": evaluation.angle,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return EvaluateResponse(
        expression=evaluation.expression,
        normalized=evaluation.normalized,
        result=evaluation.result,
        result_text=evaluation.result_text,
        angle=evaluation.angle,
        elapsed_ms=elapsed,
    )


@app.get("/api/v1/history", response_model=list[HistoryItem], tags=["cálculo"])
def get_history(request: Request, limit: int = Query(20, ge=1, le=50)) -> list[HistoryItem]:
    client = _client_id(request)
    items = [item for item in _history if item["client"] == client][:limit]
    return [
        HistoryItem(
            expression=item["expression"],
            result_text=item["result_text"],
            result=item["result"],
            angle=item["angle"],
            created_at=item["created_at"],
        )
        for item in items
    ]


@app.delete("/api/v1/history", tags=["cálculo"])
def clear_history(request: Request) -> dict:
    client = _client_id(request)
    keep = deque((item for item in _history if item["client"] != client), maxlen=50)
    _history.clear()
    _history.extend(keep)
    return {"cleared": True}


# --------------------------------------------------------------------------- #
# Interfaz web
# --------------------------------------------------------------------------- #


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest() -> JSONResponse:
    return JSONResponse(
        {
            "name": "Calculadora Vibe",
            "short_name": "CalcVibe",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#0c0d11",
            "theme_color": "#0c0d11",
            "icons": [],
        }
    )


@app.exception_handler(404)
async def not_found(request: Request, exc) -> JSONResponse:
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=404,
            content={"detail": {"code": "not_found", "message": "Ese endpoint no existe."}},
        )
    return JSONResponse(
        status_code=404,
        content={"detail": {"code": "not_found", "message": "Página no encontrada."}},
    )


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# CalcVibe

Calculadora científica con interfaz web y API REST en **FastAPI**, desplegada en
Google Cloud Run. El cálculo se resuelve en el servidor con un parser `ast` y
lista blanca de nodos: no hay `eval()` en ninguna parte.

Taller de *vibe coding* de [CIBERWEB](https://www.ciberweb.cl).

**App:** https://calculadora.ciberweb.cloud
**URL de Cloud Run:** https://calculadora-vibe-pa2dins5eq-uc.a.run.app
**API docs:** https://calculadora-vibe-pa2dins5eq-uc.a.run.app/api/docs

![Interfaz de CalcVibe](code/docs/preview.png)

## Contenido del repositorio

| Ruta | Qué es |
|---|---|
| `code/` | Aplicación: motor de cálculo, API FastAPI, interfaz web, pruebas |
| `code/Dockerfile` | Imagen para Cloud Run |
| `cloudbuild.yaml` | Build y despliegue con Cloud Build |
| `deploy.sh` | Despliegue en un comando |
| `DEPLOY.md` | Paso a paso completo, de cero a dominio propio |
| `.github/workflows/ci.yml` | Tests y build de imagen en cada push |

## Arranque rápido

```bash
cd code
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest httpx
pytest -q
uvicorn app.main:app --reload --port 8000
```

La documentación de la API vive en `/api/docs` y el detalle del despliegue en
[DEPLOY.md](DEPLOY.md).

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/v1/evaluate` | Calcula una expresión |
| `GET` | `/api/v1/history` | Últimas operaciones del cliente |
| `DELETE` | `/api/v1/history` | Vacía el historial |
| `GET` | `/api/v1/health` | Estado y versión |
| `GET` | `/api/v1/constants` | Constantes y funciones |

Licencia MIT.

# CalcVibe · calculadora con API en Python

Calculadora científica con interfaz web y API REST en **FastAPI**. Todo el
cálculo ocurre en el servidor: la expresión se parsea con `ast` y se recorre
un árbol de nodos permitidos. No hay `eval()` en ninguna parte.

Hecha como taller de *vibe coding* de [CIBERWEB](https://www.ciberweb.cl).

**Demo:** https://calculadora-vibe-911321995131.us-central1.run.app
**Dominio propio:** https://calculadora.ciberweb.cloud

![Interfaz de CalcVibe](docs/preview.png)

```
code/
  app/
    calculator.py        motor seguro (parser + lista blanca + dominio)
    main.py              API FastAPI y servido de la interfaz
    static/
      index.html         interfaz
      styles.css         estilos
      app.js             lógica de UI y llamadas a la API
  tests/
    test_calculator.py   pruebas del motor
    test_api.py          pruebas HTTP
  Dockerfile             imagen para Cloud Run
  requirements.txt
```

## Ejecutar en local

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Interfaz: <http://localhost:8000>
- Swagger: <http://localhost:8000/api/docs>

## Pruebas

```bash
pip install pytest httpx
pytest -q
```

## API

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/v1/evaluate` | Calcula una expresión |
| `GET` | `/api/v1/history` | Últimas operaciones del cliente |
| `DELETE` | `/api/v1/history` | Vacía el historial |
| `GET` | `/api/v1/health` | Estado y versión |
| `GET` | `/api/v1/constants` | Constantes y funciones disponibles |

```bash
curl -s https://DOMINIO/api/v1/evaluate \
  -H 'Content-Type: application/json' \
  -d '{"expression":"sin(30)+sqrt(81)","angle":"deg"}'
```

```json
{
  "expression": "sin(30)+sqrt(81)",
  "normalized": "sin(30)+sqrt(81)",
  "result": 9.5,
  "result_text": "9.5",
  "angle": "deg",
  "elapsed_ms": 0.041
}
```

Los errores vuelven con `400` y un cuerpo `{"detail": {"code": ..., "message": ...}}`.

## Qué acepta el motor

- Operadores `+ - * / ^ %`, paréntesis y unarios.
- Funciones: `sin cos tan asin acos atan sqrt cbrt ln log log2 exp abs
  factorial round floor ceil sign mod`.
- Constantes `pi`, `e`, `tau` y `ans` (resultado anterior).
- Notación de la interfaz: `× ÷ − √ π`, factorial postfijo (`5!`),
  porcentaje (`15%` = 0.15) y multiplicación implícita (`2pi`, `3(4+1)`).
- Grados o radianes según `angle`.

Límites: expresión de 512 caracteres, 256 nodos, profundidad 32 y resultados
acotados para evitar desbordes.

## Despliegue en Google Cloud Run

```bash
PROJECT_ID=tu-proyecto
REGION=us-central1
SERVICE=calculadora

gcloud run deploy $SERVICE \
  --source . \
  --project $PROJECT_ID \
  --region $REGION \
  --allow-unauthenticated \
  --port 8080 \
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 4
```

Cloud Run construye la imagen con el `Dockerfile` incluido. El puerto se toma
de la variable `PORT` que inyecta la plataforma.

## Dominio propio

```bash
gcloud beta run domain-mappings create \
  --service $SERVICE \
  --domain calculadora.tudominio.cl \
  --region $REGION
```

El comando devuelve los registros DNS (normalmente `CNAME` a
`ghs.googlehosted.com`); se crean en el proveedor del dominio y el certificado
TLS se emite solo.

> Los mapeos de dominio de Cloud Run **no están disponibles** en
> `southamerica-west1` ni `southamerica-east1` (devuelven `501`). Para usar
> dominio propio hay que desplegar en una región soportada, como `us-central1`.

## Variables de entorno

| Variable | Por defecto | Uso |
|---|---|---|
| `PORT` | `8080` | puerto de escucha |
| `HISTORY_SALT` | `calculadora-vibe` | sal para anonimizar el historial |

## Licencia

MIT.

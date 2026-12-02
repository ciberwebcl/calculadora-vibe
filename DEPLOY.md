# Paso a paso: de cero a producción

Recorrido completo del proyecto `calculadora-vibe`, en el orden real en que se
hizo. Tiempo total: unos 30 minutos. Todos los comandos están probados en
Windows 11 con git-bash; en Linux/macOS cambia solo la ruta de `gcloud`.

## 0. Requisitos

- Cuenta de Google Cloud con una cuenta de facturación activa.
- Cuenta de GitHub.
- Un dominio propio (aquí: `ciberweb.cloud`, con DNS en Hostinger).
- Python 3.12 o superior, Git.
- Opcional: `gh` (GitHub CLI) y `gcloud` (Cloud SDK).

## 1. Estructura del código

```
code/
  app/
    calculator.py     motor: normaliza la expresión y la evalúa con ast
    main.py           API FastAPI + servido de la interfaz
    static/           index.html, styles.css, app.js
  tests/              44 pruebas (motor y HTTP)
  Dockerfile          imagen para Cloud Run
  requirements.txt
```

La idea central: **el cálculo ocurre en el servidor**. El navegador solo arma la
expresión y pinta la respuesta. El motor no usa `eval()`: parsea con `ast` y
recorre un árbol de nodos permitidos.

## 2. Correr en local

```bash
cd code
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install pytest httpx
pytest -q                          # 44 passed
uvicorn app.main:app --reload --port 8000
```

- Interfaz: <http://localhost:8000>
- Swagger: <http://localhost:8000/api/docs>

Prueba rápida de la API:

```bash
curl -s http://127.0.0.1:8000/api/v1/evaluate \
  -H 'Content-Type: application/json' \
  -d '{"expression":"sin(30)+sqrt(81)","angle":"deg"}'
```

## 3. Subir a GitHub

```bash
git init -b main
git add -A
git commit -m "Calculadora FastAPI con interfaz web y API de calculo segura"
gh repo create calculadora-vibe --public --source=. --remote=origin --push
```

Si `git push` se queda colgado esperando credenciales de Windows:

```bash
gh auth setup-git
export GIT_TERMINAL_PROMPT=0
```

El workflow `.github/workflows/ci.yml` corre solo en cada push: instala
dependencias, ejecuta `pytest` y construye la imagen Docker. El archivo
`code/pytest.ini` con `pythonpath = .` es lo que evita el
`ModuleNotFoundError: No module named 'app'` en el runner.

## 4. Preparar Google Cloud

```bash
gcloud auth login
gcloud projects create calculadora-vibe
gcloud billing projects link calculadora-vibe \
  --billing-account=01121B-D3BD75-AA8100
gcloud config set project calculadora-vibe
gcloud config set run/region us-central1
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com
```

En Windows con git-bash, `gcloud.cmd` solo funciona desde su propio directorio y
los argumentos con espacios lo rompen:

```bash
cd "$LOCALAPPDATA/Google/Cloud SDK/google-cloud-sdk/bin"
./gcloud.cmd run deploy ... --memory=512Mi     # --flag=valor, sin espacios
```

## 5. Desplegar en Cloud Run

```bash
gcloud run deploy calculadora-vibe \
  --source=C:/ruta/al/proyecto/code \
  --project=calculadora-vibe \
  --region=us-central1 \
  --platform=managed \
  --allow-unauthenticated \
  --port=8080 \
  --memory=512Mi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=4
```

Qué hace cada cosa:

- `--source`: Cloud Build detecta el `Dockerfile`, construye la imagen y la
  publica en Artifact Registry. No hace falta subirla a mano.
- `--allow-unauthenticated`: servicio público, sin login de Google.
- `--port=8080`: el contenedor debe escuchar en `${PORT}`.
- `--min-instances=0`: escala a cero cuando nadie usa la app, así no cobra en
  reposo (la primera visita tarda unos 2 s en despertar).
- `--max-instances=4`: techo de costo ante un pico de tráfico.

Al terminar imprime la URL:

```
https://calculadora-vibe-pa2dins5eq-uc.a.run.app
```

## 6. Verificar en producción

```bash
URL=https://calculadora-vibe-pa2dins5eq-uc.a.run.app
curl -s $URL/api/v1/health
curl -s -X POST $URL/api/v1/evaluate \
  -H 'Content-Type: application/json' \
  -d '{"expression":"2^10+sqrt(81)"}'
curl -s $URL/ | grep -c "CalcVibe"
```

No basta con que el deploy diga "Done": hay que ver la API respondiendo y el
HTML con los últimos cambios.

## 7. Dominio propio

**Aviso importante:** los mapeos de dominio de Cloud Run no existen en
`southamerica-west1` ni `southamerica-east1` (devuelven `501`). Por eso el
servicio quedó en `us-central1`.

```bash
gcloud beta run domain-mappings create \
  --service=calculadora-vibe \
  --domain=calculadora.ciberweb.cloud \
  --region=us-central1
```

Si el componente `beta` no está instalado, se crea por REST:

```bash
TOKEN=$(gcloud auth print-access-token)
curl -s -X POST \
  "https://us-central1-run.googleapis.com/apis/domains.cloudrun.com/v1/namespaces/calculadora-vibe/domainmappings" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"kind":"DomainMapping",
       "metadata":{"name":"calculadora.ciberweb.cloud","namespace":"calculadora-vibe"},
       "spec":{"routeName":"calculadora-vibe"}}'
```

El mapping devuelve el registro DNS que hay que crear:

```json
{"name": "calculadora", "rrdata": "ghs.googlehosted.com.", "type": "CNAME"}
```

En el panel del dominio (Hostinger, en este caso):

```
Tipo:     CNAME
Nombre:   calculadora
Destino:  ghs.googlehosted.com
TTL:      3600
```

Luego el certificado TLS se emite solo. Se verifica con:

```bash
curl -sI https://calculadora.ciberweb.cloud | head -3
```

Puede tardar entre 15 y 60 minutos desde que el DNS resuelve.

## 8. Actualizar la app

Con Cloud Run desplegando desde código, el ciclo es:

```bash
git add -A && git commit -m "cambio" && git push
gcloud run deploy calculadora-vibe --source=./code --region=us-central1
```

El primer paso dispara los tests en GitHub; el segundo publica la nueva
revisión y mueve el 100% del tráfico.

## 9. Costos y operación

- **Cloud Run**: capa gratuita de 2 millones de peticiones al mes. Con
  `min-instances=0` un taller como este queda en 0 USD.
- **Cloud Build**: 120 minutos de build al día sin costo.
- **Artifact Registry**: cobra almacenamiento por GB al mes (la imagen pesa
  unos 60 MB).
- **Logs**: `gcloud run services logs read calculadora-vibe --region=us-central1`
- **Borrar todo**: `gcloud projects delete calculadora-vibe`

## 10. Errores que aparecieron en el camino

| Síntoma | Causa | Solución |
|---|---|---|
| `501` al crear el dominio | Región sudamericana sin soporte de mappings | desplegar en `us-central1` |
| `ModuleNotFoundError: app` en CI | pytest no encontraba el paquete | `pytest.ini` con `pythonpath = .` |
| `git push` colgado | Git Credential Manager esperando ventana | `gh auth setup-git` |
| `unrecognized arguments: --region` | comando `gcloud run` en vez de `gcloud beta run` | usar `beta` o la API REST |
| `log2(8)` daba error de sintaxis | regex de multiplicación implícita | tokenizador en `normalize()` |
| `√16` daba `sqrt16` | falta de paréntesis al normalizar | caso especial con regex |

#!/usr/bin/env bash
# Despliegue completo en Google Cloud Run.
# Uso: ./deploy.sh [PROJECT_ID] [REGION] [SERVICIO]
set -euo pipefail

PROJECT_ID="${1:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${2:-southamerica-west1}"
SERVICE="${3:-calculadora}"

echo "Proyecto: $PROJECT_ID"
echo "Región:   $REGION"
echo "Servicio: $SERVICE"

gcloud config set project "$PROJECT_ID"

echo "→ Habilitando APIs necesarias"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com --project "$PROJECT_ID"

if ! gcloud artifacts repositories describe calculadora \
      --location "$REGION" --project "$PROJECT_ID" >/dev/null 2>&1; then
  echo "→ Creando repositorio de imágenes"
  gcloud artifacts repositories create calculadora \
    --repository-format=docker \
    --location "$REGION" \
    --description="Imágenes de la calculadora" \
    --project "$PROJECT_ID"
fi

echo "→ Construyendo y desplegando con Cloud Build"
gcloud builds submit . \
  --config cloudbuild.yaml \
  --project "$PROJECT_ID" \
  --substitutions "_REGION=$REGION,_SERVICE=$SERVICE" \
  --async=false

echo "→ URL del servicio"
gcloud run services describe "$SERVICE" \
  --region "$REGION" --project "$PROJECT_ID" \
  --format='value(status.url)'

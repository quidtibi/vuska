#!/bin/bash
# Script per avviare il server con auto_fetch abilitato

cd "$(dirname "$0")"

# Attiva virtual environment
source venv/bin/activate

# Imposta PYTHONPATH
export PYTHONPATH="${PYTHONPATH}:$(pwd)/src"

echo "=========================================="
echo "Starting Meteonet API server"
echo "=========================================="
echo "Auto-fetch service will check stations every 5 minutes"
echo "API will be available at http://0.0.0.0:8000"
echo "Docs at http://0.0.0.0:8000/docs"
echo "Admin at http://0.0.0.0:8000/admin"
echo "Auto-fetch status at http://0.0.0.0:8000/apiV1/auto-fetch/status"
echo "=========================================="
echo ""
echo "Configure LOG_LEVEL in .env file (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
echo ""

# Avvia uvicorn
uvicorn vuska.main:app --host 0.0.0.0 --port 8000

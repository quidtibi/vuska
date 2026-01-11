FROM python:3.11-slim

# Variabili d'ambiente per Python
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Crea directory di lavoro
WORKDIR /app

# Copia e installa dipendenze
COPY pyproject.toml ./
RUN pip install -e .

# Crea directory data per i database (verrà montata come volume)
RUN mkdir -p /app/data/yearly

# Espone porta 8000
EXPOSE 8000

# Comando di avvio con reload per development
CMD ["uvicorn", "vuska.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

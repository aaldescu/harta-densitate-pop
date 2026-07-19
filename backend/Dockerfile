FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-instalează extensia spatial DuckDB în imagine (evită descărcarea la runtime).
RUN python -c "import duckdb; duckdb.connect(':memory:').execute('INSTALL spatial;')"

COPY app ./app

EXPOSE 8000
# Datele (harta.duckdb, tiles.pmtiles) se montează în /data (vezi docker-compose).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

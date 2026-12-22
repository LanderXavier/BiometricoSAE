FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# LibreOffice Calc convierte a PDF el formato oficial de permisos llenado con openpyxl
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-calc fonts-crosextra-carlito fonts-crosextra-caladea fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY templates ./templates
COPY scripts ./scripts
COPY tests ./tests
COPY pytest.ini .

# Sin privilegios de root dentro del contenedor
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

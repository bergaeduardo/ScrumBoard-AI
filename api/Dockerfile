FROM python:3.12-slim
WORKDIR /app
# Install build deps needed by some packages (e.g. psycopg2)
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
# Create minimal package stub so hatchling editable install succeeds before source copy
RUN mkdir -p app && python -c "open('app/__init__.py','w').close()"
RUN pip install --no-cache-dir numpy && pip install --no-cache-dir -e ".[dev]"
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

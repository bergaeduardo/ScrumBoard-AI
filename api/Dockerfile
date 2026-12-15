FROM python:3.12-slim
WORKDIR /app
# Install build deps needed by some packages (e.g. psycopg2) and git
# (criterion_executor/verify necesitan el binario git dentro del contenedor)
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev git && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
# Create minimal package stub so hatchling editable install succeeds before source copy
RUN mkdir -p app && python -c "open('app/__init__.py','w').close()"
RUN pip install --no-cache-dir numpy && pip install --no-cache-dir -e ".[dev]"
COPY . .
RUN chmod +x entrypoint.sh
EXPOSE 8000
CMD ["./entrypoint.sh"]

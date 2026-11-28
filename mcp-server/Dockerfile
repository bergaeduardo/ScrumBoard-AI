FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir fastmcp httpx prometheus-client

COPY . .

ENV AGENT_TOKEN=""
ENV API_BASE_URL="http://api:8000"

CMD ["python", "server.py"]

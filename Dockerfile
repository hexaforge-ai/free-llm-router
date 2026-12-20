FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1

EXPOSE 8787
CMD ["python", "-m", "free_llm_router", "--host", "0.0.0.0", "--port", "8787", "--no-ollama"]

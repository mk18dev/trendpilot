FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY trendpilot ./trendpilot
COPY config.example.toml ./config.example.toml

# No requirements.txt on purpose: runtime is standard library only.
RUN mkdir -p /app/data && useradd -u 10001 -m pilot && chown -R pilot /app
USER pilot

VOLUME ["/app/data"]
EXPOSE 8080
CMD ["python", "-m", "trendpilot", "serve", "--host", "0.0.0.0", "--port", "8080"]

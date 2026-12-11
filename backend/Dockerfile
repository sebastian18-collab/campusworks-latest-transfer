FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN --mount=type=secret,id=session_ca if [ -f /run/secrets/session_ca ]; then export PIP_CERT=/run/secrets/session_ca; fi; pip wheel --no-cache-dir --wheel-dir=/wheels -r requirements.txt
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data
WORKDIR /app
COPY --chown=1000:1000 . .
RUN --mount=type=bind,from=builder,source=/wheels,target=/wheels pip install --no-cache-dir --no-index /wheels/*.whl && useradd --uid 1000 --create-home campus && mkdir /data && chown campus /data
USER campus
EXPOSE 8100
CMD ["sh","scripts/start.sh"]

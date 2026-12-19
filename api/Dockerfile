FROM python:3.12-alpine
# Install runtime certificates and native libraries needed by Python dependencies.
RUN apk upgrade --no-cache && apk add --no-cache libstdc++ ca-certificates
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 120 --retries 10 -r requirements.txt
COPY --chown=10001:10001 app app
COPY --chown=10001:10001 migrations migrations
COPY --chown=10001:10001 alembic.ini .
COPY --chown=10001:10001 evaluate.py evaluation.json performance.py ./
# Run as an unprivileged user and apply schema migrations before serving HTTP.
USER 10001:10001
EXPOSE 8100
CMD ["sh","-c","alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8100 --no-access-log"]

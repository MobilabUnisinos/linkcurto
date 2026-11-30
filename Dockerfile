FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV LINKCURTO_DB_PATH=/tmp/linkcurto.db

RUN useradd --no-create-home --shell /usr/sbin/nologin linkcurto
USER linkcurto

# Render e Cloud Run injetam a variável PORT
# `exec` entrega os sinais ao uvicorn; sem access log, para não registrar IP (SPEC §3)
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8080}\" --no-access-log"]

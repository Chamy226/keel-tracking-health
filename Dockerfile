FROM python:3.12.15-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY src ./src
COPY demo ./demo
COPY demo/dictionary.yaml demo/events.jsonl data/
COPY .streamlit ./.streamlit

ENV KEEL_DUCKDB_PATH=/var/keel/keel.duckdb

EXPOSE 8501

CMD ["streamlit", "run", "app.py", "--server.address", "0.0.0.0", "--server.port", "8501", "--server.headless", "true"]

FROM python:3.10-slim

WORKDIR /app

COPY services/mqtt_collector/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared DB manager and collector script
COPY db_manager.py .
COPY services/mqtt_collector/collector.py .

ENV PYTHONUNBUFFERED=1
ENV DB_PATH=/app/data/wtp_history.db

CMD ["python", "collector.py"]

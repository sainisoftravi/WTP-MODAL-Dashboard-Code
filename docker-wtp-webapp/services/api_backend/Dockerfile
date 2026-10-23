FROM python:3.10-slim

WORKDIR /app

COPY services/api_backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared DB manager and API service
COPY db_manager.py .
COPY services/api_backend/main.py .

ENV PYTHONUNBUFFERED=1
ENV PORT=8000
ENV HOST=0.0.0.0
ENV DB_PATH=/app/data/wtp_history.db

EXPOSE 8000

CMD ["python", "main.py"]

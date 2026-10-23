FROM python:3.10-slim

WORKDIR /app

COPY services/web_frontend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy frontend server and static/templates
COPY services/web_frontend/app.py .
COPY templates ./templates
COPY static ./static

ENV PYTHONUNBUFFERED=1
ENV PORT=5000
ENV HOST=0.0.0.0
ENV API_BACKEND_URL=http://wtp-api-backend:8000
ENV API_WS_URL=ws://wtp-api-backend:8000/ws

EXPOSE 5000

CMD ["python", "app.py"]

FROM python:3.10-slim

WORKDIR /app

# Install basic system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    usbutils \
    && rm -rf /var/lib/apt/lists/*

# Install Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY . .

# Ensure data and upload directories exist
RUN mkdir -p /app/data /app/static/images

# Declare persistent data volume
VOLUME ["/app/data"]

# Expose Web Dashboard Port
EXPOSE 5000

# Command to run application
CMD ["python", "web_app.py"]


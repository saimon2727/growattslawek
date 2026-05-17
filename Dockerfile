FROM python:3.11-slim

LABEL maintainer="growattslawek"
LABEL description="Growatt inverter data bridge - MQTT & proxy for Home Assistant"
LABEL version="1.0.0"

# System dependencies
RUN apt-get update && apt-get install -y \
    tzdata \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Working directory
WORKDIR /app

# Copy requirements first (layer caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/
COPY config/ ./config/

# Create logs directory
RUN mkdir -p /app/logs

# Non-root user for security
RUN useradd -m -u 1000 growatt && \
    chown -R growatt:growatt /app

USER growatt

# Expose Growatt port
EXPOSE 5279

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import socket; s=socket.socket(); s.settimeout(5); s.connect(('localhost', 5279)); s.close()" || exit 1

# Run application
CMD ["python", "-u", "src/main.py"]
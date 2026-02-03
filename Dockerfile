# PDF Downloader Docker Image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for better caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY pdf_downloader.py .

# Create output directory
RUN mkdir -p /data

# Set the entrypoint
ENTRYPOINT ["python", "pdf_downloader.py"]

# Default command
CMD ["--output", "/data", "--datasets", "8", "9", "10", "11", "--workers", "10"]

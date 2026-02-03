#!/bin/bash
# DOJ PDF Downloader Runner Script
# Usage: ./run_download.sh [dataset_numbers...]
# Example: ./run_download.sh 8 9 10 11

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${OUTPUT_DIR:-$(dirname "$SCRIPT_DIR")/downloaded_pdfs}"
WORKERS="${WORKERS:-10}"
IMAGE_NAME="doj-pdf-downloader:latest"

# Create output directory if it doesn't exist
mkdir -p "$OUTPUT_DIR"

# Default datasets if none specified
if [ $# -eq 0 ]; then
    DATASETS=(8 9 10 11)
else
    DATASETS=("$@")
fi

echo "================================================"
echo "DOJ Epstein Disclosure PDF Downloader"
echo "================================================"
echo "Output directory: $OUTPUT_DIR"
echo "Parallel workers: ${WORKERS}"
echo "Datasets to download: ${DATASETS[*]}"
echo "================================================"
echo ""

# Build the Docker image if it doesn't exist
if ! docker image inspect "$IMAGE_NAME" > /dev/null 2>&1; then
    echo "Building Docker image..."
    docker build -t "$IMAGE_NAME" "$SCRIPT_DIR"
fi

# Run the container
docker run --rm \
    -v "$OUTPUT_DIR:/data" \
    "$IMAGE_NAME" \
    --output /data \
    --datasets "${DATASETS[@]}" \
    --workers "$WORKERS"

echo ""
echo "Download complete!"
echo "PDFs saved to: $OUTPUT_DIR"

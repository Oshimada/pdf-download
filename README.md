# DOJ Epstein Disclosure PDF Downloader

A containerized Python tool that downloads all PDF files from the DOJ Epstein disclosure pages, handling pagination automatically.

## Target URLs

- https://www.justice.gov/epstein/doj-disclosures/data-set-8-files
- https://www.justice.gov/epstein/doj-disclosures/data-set-9-files
- https://www.justice.gov/epstein/doj-disclosures/data-set-10-files
- https://www.justice.gov/epstein/doj-disclosures/data-set-11-files

## Features

- 🔍 Automatically discovers all PDF links on each page
- 📄 Handles pagination (pages with `?page=X` parameters)
- 🚀 **Parallel downloads** with configurable worker count (default: 10)
- 📦 Runs in a Docker container
- 📊 Generates a summary report of downloads
- ⚠️ Handles errors gracefully and reports failures
- 🔒 Thread-safe operations for reliable parallel processing

## Quick Start

### Using Docker Compose

```bash
# Build and run
docker-compose up --build

# PDFs will be downloaded to ../downloaded_pdfs/
```

### Using the Shell Script

```bash
# Make executable
chmod +x run_download.sh

# Download all datasets (8, 9, 10, 11) with 10 parallel workers
./run_download.sh

# Download specific datasets
./run_download.sh 8 9

# With custom output directory
OUTPUT_DIR=/path/to/output ./run_download.sh

# With custom number of parallel workers
WORKERS=20 ./run_download.sh
```

### Using Docker Directly

```bash
# Build the image
docker build -t doj-pdf-downloader .

# Run with default settings (datasets 8, 9, 10, 11 with 10 workers)
docker run --rm -v /path/to/output:/data doj-pdf-downloader

# Run with specific datasets and more workers
docker run --rm -v /path/to/output:/data doj-pdf-downloader --datasets 8 9 --workers 20
```

### Running Without Docker

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the downloader
python pdf_downloader.py --output ./downloaded_pdfs --datasets 8 9 10 11
```

## Command Line Options

```
usage: pdf_downloader.py [-h] [-o OUTPUT] [-d DELAY] [--datasets DATASETS [DATASETS ...]] [-w WORKERS]

Download PDFs from DOJ Epstein disclosure pages

optional arguments:
  -h, --help            show this help message and exit
  -o OUTPUT, --output OUTPUT
                        Output directory for downloaded PDFs (default: ./downloaded_pdfs)
  -d DELAY, --delay DELAY
                        Delay between page requests in seconds (default: 1.0)
  --datasets DATASETS [DATASETS ...]
                        Dataset numbers to download (default: 8 9 10 11)
  -w WORKERS, --workers WORKERS
                        Number of parallel download workers (default: 5)
```

## Output Structure

```
downloaded_pdfs/
├── DataSet_8/
│   ├── file1.pdf
│   ├── file2.pdf
│   └── ...
├── DataSet_9/
│   └── ...
├── DataSet_10/
│   └── ...
├── DataSet_11/
│   └── ...
└── download_summary.json
```

## Download Summary

After completion, a `download_summary.json` file is created with:

```json
{
  "timestamp": "2026-02-03T10:30:00",
  "duration_seconds": 120.5,
  "total_found": 150,
  "total_downloaded": 148,
  "total_failed": 2,
  "results": [
    {
      "dataset": "DataSet_8",
      "url": "https://www.justice.gov/epstein/doj-disclosures/data-set-8-files",
      "total_found": 50,
      "downloaded": 50,
      "failed": 0
    }
  ],
  "failed_downloads": [
    {
      "url": "https://...",
      "filename": "file.pdf",
      "error": "Connection timeout"
    }
  ]
}
```

## Notes

- **Parallel downloads**: Uses 10 concurrent workers by default for fast downloads
- Duplicate URLs are automatically skipped
- If a filename already exists, a hash suffix is added to make it unique
- The script handles pagination automatically by detecting "?page=X" links
- Progress is printed to the console in real-time with thread-safe output
- Each worker uses its own HTTP session to avoid connection issues

## Troubleshooting

### 401 Unauthorized errors

The DOJ website may require specific headers. The script includes browser-like headers, but if issues persist, try increasing the delay:

```bash
DELAY=3.0 ./run_download.sh
```

### Connection timeouts

For slow connections, increase the timeout in the code or use a slower delay:

```bash
DELAY=2.0 ./run_download.sh
```

### Missing PDFs

Check the `download_summary.json` file for any failed downloads and their error messages.

#!/usr/bin/env python3
"""
DOJ Epstein Disclosure PDF Downloader
Downloads all PDF files from the DOJ disclosure pages, handling pagination.
"""

import os
import sys
import re
import time
import argparse
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, parse_qs, urlencode
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import List, Set, Optional, Tuple
import hashlib
import json
from datetime import datetime
import threading
from queue import Queue


@dataclass
class PDFLink:
    """Represents a PDF link found on a page."""
    url: str
    filename: str
    source_page: str
    page_number: int


class DOJPDFDownloader:
    """Downloads PDFs from DOJ disclosure pages."""
    
    BASE_URL = "https://www.justice.gov"
    
    # Headers to mimic a real browser
    HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
        'Cache-Control': 'max-age=0',
    }
    
    def __init__(self, output_dir: str, delay: float = 1.0, max_workers: int = 5):
        self.output_dir = Path(output_dir)
        self.delay = delay
        self.max_workers = max_workers
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)
        self.downloaded_urls: Set[str] = set()
        self.failed_downloads: List[dict] = []
        # Thread-safe locks
        self._url_lock = threading.Lock()
        self._file_lock = threading.Lock()
        self._print_lock = threading.Lock()
        self._counter_lock = threading.Lock()
        self._download_counter = 0
        self._total_to_download = 0
    
    def _safe_print(self, message: str):
        """Thread-safe printing."""
        with self._print_lock:
            print(message)
        
    def get_page(self, url: str, retries: int = 3) -> Optional[BeautifulSoup]:
        """Fetch a page and return BeautifulSoup object."""
        for attempt in range(retries):
            try:
                print(f"  Fetching: {url}")
                response = self.session.get(url, timeout=30)
                response.raise_for_status()
                return BeautifulSoup(response.text, 'html.parser')
            except requests.RequestException as e:
                print(f"  Attempt {attempt + 1}/{retries} failed: {e}")
                if attempt < retries - 1:
                    time.sleep(self.delay * (attempt + 1))
        return None
    
    def find_pdf_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Find all PDF links on a page."""
        pdf_links = []
        
        # Find all anchor tags
        for link in soup.find_all('a', href=True):
            href = link['href']
            
            # Check if it's a PDF link
            if '.pdf' in href.lower():
                # Make absolute URL
                if href.startswith('/'):
                    full_url = urljoin(self.BASE_URL, href)
                elif href.startswith('http'):
                    full_url = href
                else:
                    full_url = urljoin(base_url, href)
                
                pdf_links.append(full_url)
        
        return list(set(pdf_links))  # Remove duplicates
    
    def get_max_page(self, soup: BeautifulSoup) -> int:
        """Determine the maximum page number from pagination."""
        max_page = 1
        
        # Look for pagination elements
        # Common patterns: ?page=X, page links, "last" link
        
        # Method 1: Look for pager items
        pager = soup.find('nav', class_='pager') or soup.find('ul', class_='pager') or soup.find('div', class_='pager')
        if pager:
            # Find all page links
            page_links = pager.find_all('a', href=True)
            for link in page_links:
                href = link['href']
                # Extract page number from URL
                if 'page=' in href:
                    match = re.search(r'page=(\d+)', href)
                    if match:
                        page_num = int(match.group(1))
                        max_page = max(max_page, page_num + 1)  # page param is 0-indexed
        
        # Method 2: Look for pagination list items
        pagination = soup.find_all('li', class_=re.compile(r'pager|page'))
        for item in pagination:
            link = item.find('a', href=True)
            if link:
                href = link['href']
                if 'page=' in href:
                    match = re.search(r'page=(\d+)', href)
                    if match:
                        page_num = int(match.group(1))
                        max_page = max(max_page, page_num + 1)
        
        # Method 3: Look for "last" page link
        last_link = soup.find('a', {'title': re.compile(r'last|Last', re.I)})
        if last_link and 'href' in last_link.attrs:
            match = re.search(r'page=(\d+)', last_link['href'])
            if match:
                max_page = max(max_page, int(match.group(1)) + 1)
        
        # Method 4: Look for page numbers in text
        page_items = soup.find_all(['a', 'span'], class_=re.compile(r'page'))
        for item in page_items:
            text = item.get_text().strip()
            if text.isdigit():
                max_page = max(max_page, int(text))
        
        return max_page
    
    def scrape_dataset_page(self, dataset_url: str, dataset_name: str) -> List[PDFLink]:
        """Scrape all PDF links from a dataset page, handling pagination."""
        all_pdf_links = []
        
        print(f"\n{'='*60}")
        print(f"Processing: {dataset_name}")
        print(f"URL: {dataset_url}")
        print('='*60)
        
        # Get first page to determine pagination
        soup = self.get_page(dataset_url)
        if not soup:
            print(f"  ERROR: Could not fetch {dataset_url}")
            return []
        
        max_page = self.get_max_page(soup)
        print(f"  Found {max_page} page(s)")
        
        # Process all pages
        for page_num in range(max_page):
            if page_num == 0:
                page_url = dataset_url
                current_soup = soup
            else:
                # Construct paginated URL
                if '?' in dataset_url:
                    page_url = f"{dataset_url}&page={page_num}"
                else:
                    page_url = f"{dataset_url}?page={page_num}"
                
                time.sleep(self.delay)
                current_soup = self.get_page(page_url)
                
                if not current_soup:
                    print(f"  WARNING: Could not fetch page {page_num + 1}")
                    continue
            
            # Find PDF links on this page
            pdf_urls = self.find_pdf_links(current_soup, page_url)
            print(f"  Page {page_num + 1}: Found {len(pdf_urls)} PDF link(s)")
            
            for url in pdf_urls:
                filename = self.extract_filename(url)
                pdf_link = PDFLink(
                    url=url,
                    filename=filename,
                    source_page=page_url,
                    page_number=page_num + 1
                )
                all_pdf_links.append(pdf_link)
        
        print(f"  Total PDFs found for {dataset_name}: {len(all_pdf_links)}")
        return all_pdf_links
    
    def extract_filename(self, url: str) -> str:
        """Extract a clean filename from URL."""
        parsed = urlparse(url)
        path = parsed.path
        
        # Get the filename from path
        filename = os.path.basename(path)
        
        # Clean up the filename
        filename = re.sub(r'[^\w\-_\.]', '_', filename)
        
        # Ensure it ends with .pdf
        if not filename.lower().endswith('.pdf'):
            filename += '.pdf'
        
        return filename
    
    def download_pdf(self, pdf_link: PDFLink, dataset_dir: Path) -> Tuple[bool, str]:
        """Download a single PDF file (thread-safe)."""
        # Check for duplicate URL (thread-safe)
        with self._url_lock:
            if pdf_link.url in self.downloaded_urls:
                return True, f"SKIP (duplicate): {pdf_link.filename}"
            # Mark as being downloaded to prevent duplicates
            self.downloaded_urls.add(pdf_link.url)
        
        # Determine filepath (thread-safe)
        with self._file_lock:
            filepath = dataset_dir / pdf_link.filename
            # Handle duplicate filenames
            if filepath.exists():
                url_hash = hashlib.md5(pdf_link.url.encode()).hexdigest()[:8]
                stem = filepath.stem
                filepath = dataset_dir / f"{stem}_{url_hash}.pdf"
        
        # Update counter
        with self._counter_lock:
            self._download_counter += 1
            current = self._download_counter
            total = self._total_to_download
        
        try:
            # Create a new session for each thread to avoid connection issues
            session = requests.Session()
            session.headers.update(self.HEADERS)
            
            response = session.get(pdf_link.url, timeout=120, stream=True)
            response.raise_for_status()
            
            # Check if it's actually a PDF
            content_type = response.headers.get('content-type', '')
            warning = ""
            if 'pdf' not in content_type.lower() and 'octet-stream' not in content_type.lower():
                warning = f" (WARNING: Content-Type is {content_type})"
            
            # Save the file
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            file_size = filepath.stat().st_size / 1024  # KB
            self._safe_print(f"  [{current}/{total}] ✅ {filepath.name} ({file_size:.1f} KB){warning}")
            return True, filepath.name
            
        except Exception as e:
            with self._url_lock:
                self.failed_downloads.append({
                    'url': pdf_link.url,
                    'filename': pdf_link.filename,
                    'error': str(e)
                })
            self._safe_print(f"  [{current}/{total}] ❌ {pdf_link.filename}: {e}")
            return False, str(e)
    
    def download_dataset(self, dataset_url: str, dataset_name: str) -> dict:
        """Download all PDFs from a dataset using parallel downloads."""
        # Create dataset directory
        dataset_dir = self.output_dir / dataset_name
        dataset_dir.mkdir(parents=True, exist_ok=True)
        
        # Scrape PDF links
        pdf_links = self.scrape_dataset_page(dataset_url, dataset_name)
        
        if not pdf_links:
            return {
                'dataset': dataset_name,
                'url': dataset_url,
                'total_found': 0,
                'downloaded': 0,
                'failed': 0
            }
        
        # Reset counters for this dataset
        self._download_counter = 0
        self._total_to_download = len(pdf_links)
        
        # Download PDFs in parallel
        print(f"\n  Starting parallel downloads for {dataset_name} ({self.max_workers} workers)...")
        downloaded = 0
        failed = 0
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all download tasks
            future_to_pdf = {
                executor.submit(self.download_pdf, pdf_link, dataset_dir): pdf_link
                for pdf_link in pdf_links
            }
            
            # Process results as they complete
            for future in as_completed(future_to_pdf):
                pdf_link = future_to_pdf[future]
                try:
                    success, message = future.result()
                    if success:
                        downloaded += 1
                    else:
                        failed += 1
                except Exception as e:
                    failed += 1
                    self._safe_print(f"  ❌ Unexpected error for {pdf_link.filename}: {e}")
        
        return {
            'dataset': dataset_name,
            'url': dataset_url,
            'total_found': len(pdf_links),
            'downloaded': downloaded,
            'failed': failed
        }
    
    def run(self, datasets: List[dict]) -> dict:
        """Run the downloader for all datasets."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        results = []
        start_time = datetime.now()
        
        print("\n" + "="*60)
        print("DOJ Epstein Disclosure PDF Downloader")
        print("="*60)
        print(f"Output directory: {self.output_dir}")
        print(f"Number of datasets: {len(datasets)}")
        print(f"Parallel workers: {self.max_workers}")
        print("="*60)
        
        for dataset in datasets:
            result = self.download_dataset(dataset['url'], dataset['name'])
            results.append(result)
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        # Print summary
        print("\n" + "="*60)
        print("DOWNLOAD SUMMARY")
        print("="*60)
        
        total_found = sum(r['total_found'] for r in results)
        total_downloaded = sum(r['downloaded'] for r in results)
        total_failed = sum(r['failed'] for r in results)
        
        for result in results:
            status = "✅" if result['failed'] == 0 else "⚠️"
            print(f"{status} {result['dataset']}: {result['downloaded']}/{result['total_found']} downloaded")
        
        print("-"*60)
        print(f"Total PDFs found: {total_found}")
        print(f"Total downloaded: {total_downloaded}")
        print(f"Total failed: {total_failed}")
        print(f"Duration: {duration:.1f} seconds")
        print("="*60)
        
        # Save summary to file
        summary = {
            'timestamp': datetime.now().isoformat(),
            'duration_seconds': duration,
            'total_found': total_found,
            'total_downloaded': total_downloaded,
            'total_failed': total_failed,
            'results': results,
            'failed_downloads': self.failed_downloads
        }
        
        summary_path = self.output_dir / 'download_summary.json'
        with open(summary_path, 'w') as f:
            json.dump(summary, f, indent=2)
        print(f"\nSummary saved to: {summary_path}")
        
        return summary


def main():
    parser = argparse.ArgumentParser(
        description="Download PDFs from DOJ Epstein disclosure pages",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "-o", "--output",
        default="./downloaded_pdfs",
        help="Output directory for downloaded PDFs (default: ./downloaded_pdfs)"
    )
    
    parser.add_argument(
        "-d", "--delay",
        type=float,
        default=1.0,
        help="Delay between requests in seconds (default: 1.0)"
    )
    
    parser.add_argument(
        "--datasets",
        nargs="+",
        type=int,
        default=[8, 9, 10, 11],
        help="Dataset numbers to download (default: 8 9 10 11)"
    )
    
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=5,
        help="Number of parallel download workers (default: 5)"
    )
    
    args = parser.parse_args()
    
    # Define the datasets
    datasets = []
    for num in args.datasets:
        datasets.append({
            'name': f'DataSet_{num}',
            'url': f'https://www.justice.gov/epstein/doj-disclosures/data-set-{num}-files'
        })
    
    # Create downloader and run
    downloader = DOJPDFDownloader(
        output_dir=args.output,
        delay=args.delay,
        max_workers=args.workers
    )
    
    downloader.run(datasets)


if __name__ == "__main__":
    main()

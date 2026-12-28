# OCR-Album

![OCR-Album UI](/screenshot.jpg)

OCR-Album is a lightweight image OCR search tool for organizing and querying scanned pictures. It scans a folder of image files, extracts text using EasyOCR, stores searchable text in a local database, and exposes a browser-based control panel with an optional command-line fallback.

## Features

- Scan image folders for `.jpg`, `.png`, `.jpeg`, `.webp`, `.heic`, and `.heif` files
- Extract Chinese and English text from images using `easyocr`
- Store OCR results in a local SQLite-backed index
- Search images by text content
- Rebuild or update the database without losing the search layer
- Manage files remotely with copy, move, and delete operations from the UI

## Quick Start

1. Copy the sample config:

```bash
copy config.json.sample config.json
```

2. Edit `config.json` to set your image root folder and database path.

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Start the backend server:

```bash
python server.py
```

5. Open `webui.html` in your browser.

The web UI can create and update the database, search OCR results, and perform file operations without using `main-tui.py`.

> `main-tui.py` is optional. It is available only for direct command-line database creation or search if you prefer a terminal workflow.

## Browser UI

1. Start the backend server:

```bash
python server.py
```

2. Open `webui.html` in your browser.

3. Use the UI to:

- Create a fresh database
- Update the existing database
- Search OCR text
- Select image results for copy / move / delete operations

## Configuration

The `config.json` file contains:

- `root`: root folder to scan for images
- `db_path`: local database filename
- `use_gpu`: enable GPU for EasyOCR
- `torch_thread`: thread count for OCR processing
- `backend_host`: WebSocket host for the web UI
- `backend_port`: WebSocket port for the web UI

## Project Structure

- `server.py` — WebSocket backend for web UI operations
- `webui.html` — browser interface for search and file management
- `ocr.py` — EasyOCR wrapper for image text extraction
- `scanner.py` — image discovery, OCR indexing, and database updates
- `pathdb.py` — database wrapper for path-to-text indexing
- `main-tui.py` — optional command-line scanner and search tool
- `models/` — EasyOCR model files
- `test_img/` — example image directory

## Notes

- Keep the `models/` folder available for EasyOCR
- The UI uses WebSockets and expects `server.py` to be running
- The database is local and can be rebuilt safely from image sources

## License

This project is provided as-is. Add your license details here if desired.

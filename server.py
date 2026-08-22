import os
import sys
import sqlite3
import subprocess
import shutil
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader
import qrcode
import io
import base64

app = FastAPI(title="OpenPrint Kiosk Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = os.path.abspath("./uploads")
DATA_DIR = os.path.abspath("./data")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "kiosk.db")


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                filename TEXT,
                filepath TEXT,
                pages INTEGER,
                is_color INTEGER,
                cost REAL,
                payment_status TEXT DEFAULT 'PENDING',
                print_status TEXT DEFAULT 'WAITING',
                created_at TEXT
            )
        """)
        cursor.execute("INSERT OR IGNORE INTO settings VALUES ('bw_price', '2.0')")
        cursor.execute("INSERT OR IGNORE INTO settings VALUES ('color_price', '10.0')")
        cursor.execute("INSERT OR IGNORE INTO settings VALUES ('upi_id', 'shopowner@upi')")
        cursor.execute("INSERT OR IGNORE INTO settings VALUES ('shop_name', 'Self Print Kiosk')")
        cursor.execute("INSERT OR IGNORE INTO settings VALUES ('auto_print', 'false')")
        conn.commit()


init_db()


def get_setting(key: str, default: str = "") -> str:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row[0] if row else default


def set_setting(key: str, value: str):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        conn.commit()


# --- Cross Platform Printer Engine ---
def print_document_native(filepath: str) -> bool:
    """Send a PDF to the system default printer. Returns True on success."""
    try:
        if sys.platform == "win32":
            # Use the OS "Print" verb on Windows (works for registered PDF handlers).
            subprocess.run(
                ["powershell", "-Command",
                 f'Start-Process -FilePath "{filepath}" -Verb Print -PassThru | '
                 f'%{{Start-Sleep -Seconds 5; $_.Kill()}}'],
                check=True,
            )
            return True
        else:
            # Linux/macOS via CUPS
            subprocess.run(["lp", filepath], check=True)
            return True
    except Exception as e:
        print(f"[Printer Error]: {e}")
        return False


# --- Endpoints ---
@app.post("/api/upload")
async def handle_upload(file: UploadFile = File(...), is_color: bool = Form(False)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported for auto-page calculation.")

    order_id = datetime.now().strftime("%H%M%S") + os.urandom(2).hex().upper()
    saved_filename = f"{order_id}_{file.filename}"
    saved_path = os.path.join(UPLOAD_DIR, saved_filename)

    with open(saved_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        reader = PdfReader(saved_path)
        pages = len(reader.pages)
    except Exception:
        pages = 1

    bw_rate = float(get_setting("bw_price", "2.0"))
    color_rate = float(get_setting("color_price", "10.0"))
    rate = color_rate if is_color else bw_rate
    cost = round(pages * rate, 2)

    upi_id = get_setting("upi_id", "shopowner@upi")
    shop_name = get_setting("shop_name", "Kiosk")

    upi_payload = f"upi://pay?pa={upi_id}&pn={shop_name}&am={cost:.2f}&cu=INR&tn=Print-{order_id}"

    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(upi_payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    qr_base64 = "data:image/png;base64," + base64.b64encode(buffered.getvalue()).decode()

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, 'PENDING', 'WAITING', ?)",
            (order_id, file.filename, saved_path, pages, 1 if is_color else 0, cost, datetime.now().isoformat()),
        )
        conn.commit()

    return {
        "success": True,
        "order_id": order_id,
        "filename": file.filename,
        "pages": pages,
        "cost": cost,
        "upi_qr": qr_base64,
        "upi_link": upi_payload,
    }


@app.post("/api/orders/{order_id}/print")
def execute_print(order_id: str):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT filepath, print_status FROM orders WHERE id = ?", (order_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")

        filepath, status = row
        success = print_document_native(filepath)
        new_status = "COMPLETED" if success else "FAILED"
        cursor.execute(
            "UPDATE orders SET print_status = ?, payment_status = 'PAID' WHERE id = ?",
            (new_status, order_id),
        )
        conn.commit()
        return {"success": success, "status": new_status}


@app.get("/api/orders")
def get_orders():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 50")
        rows = [dict(r) for r in cursor.fetchall()]
        return rows


@app.get("/api/settings")
def fetch_settings():
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        return dict(cursor.fetchall())


@app.post("/api/settings")
def update_settings(data: dict):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        for k, v in data.items():
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
        conn.commit()
    return {"success": True}


# --- Static web UI ---
if os.path.exists("./public"):
    app.mount("/static", StaticFiles(directory="public"), name="static")


@app.get("/")
def serve_index():
    if os.path.exists("./public/index.html"):
        return FileResponse("./public/index.html")
    return {"message": "Kiosk server running. Place HTML in /public."}


@app.get("/admin")
def serve_admin():
    if os.path.exists("./public/admin.html"):
        return FileResponse("./public/admin.html")
    return {"message": "admin.html not found in /public."}

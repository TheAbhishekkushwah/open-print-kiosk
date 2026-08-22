# OpenPrint Kiosk 🖨️

A free, open-source, self-hosted **print-on-demand kiosk** for cyber cafés and print shops in India.
Customers scan a QR, upload a PDF from their phone, see the **exact auto-calculated cost**,
pay via a **zero-fee dynamic UPI QR** (Google Pay / PhonePe), and the shopkeeper prints it — all
with **no cloud account, no GST, no payment gateway fees**.

## Features

- **Auto page-count detection** — uses `pypdf` so a 100-page PDF can never be under-billed (fraud prevention).
- **Zero-gateway UPI QR** — direct `upi://pay?...` string to the shopkeeper's own bank account. No Razorpay, no platform cut.
- **Cross-platform printing** — `lp` on Linux/macOS (CUPS), native Print verb on Windows.
- **Shopkeeper admin** — set B&W / color rates and UPI VPA live; view the live order queue.
- **Desktop GUI** (optional) — PySide6 dashboard with a 1-click **Cloudflare Tunnel** toggle for a free public URL.
- **Free public URL** — expose the kiosk to customers' phones via `cloudflared` instead of Ngrok.

## Quick Start

### Windows (1-click)
1. Install [Python 3.10+](https://www.python.org/downloads/).
2. Double-click **`run_windows.bat`**.

### Linux / macOS
```bash
chmod +x run_linux.sh
./run_linux.sh
```

### Manual
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

The backend runs at `http://localhost:8000`.
- Customer UI: open `http://localhost:8000/` on the shop's phone or a counter tablet.
- Admin UI: open `http://localhost:8000/admin`.

## Configuration

Copy `.env.example` to `.env` and edit:

| Var | Meaning | Default |
|---|---|---|
| `PORT` | Backend port | `8000` |
| `UPI_ID` | Shopkeeper UPI VPA (e.g. `name@oksbi`) | `shopowner@upi` |
| `SHOP_NAME` | Name shown on the UPI QR | `Self Print Kiosk` |
| `BW_PRICE` | ₹ per B&W page | `2.0` |
| `COLOR_PRICE` | ₹ per color page | `10.0` |
| `ADMIN_PASSWORD` | Desktop GUI password | `change_me` |

Rates and UPI can also be changed live from the admin UI — no restart needed.

## Exposing the Kiosk to Customers (free public URL)

On the shop machine (or via the desktop GUI "Start Free Cloudflare URL" button):

```bash
npx cloudflared tunnel --url http://localhost:8000
```

Cloudflare prints a stable `https://*.trycloudflare.com` URL — put its QR on the counter.
Customers open it on their phone, upload a PDF, pay, and the shopkeeper prints.

## How It Works

```
Customer scans Shop QR
       │
       ▼
Opens Web UI on Mobile (Uploads PDF)
       │
       ▼
Backend reads exact pages (e.g. 5 × ₹2 = ₹10)
       │
       ▼
Shows Dynamic UPI QR with exact ₹10
       │
       ▼
Payment done ──▶ Shopkeeper clicks Print (or auto-print) ──▶ sends to default printer
```

## Project Structure

```
open-print-kiosk/
├── README.md
├── LICENSE                 # MIT
├── requirements.txt
├── .env.example
├── main.py                 # Desktop launcher (PySide6) + starts backend
├── server.py               # FastAPI backend (upload, UPI QR, print, admin API)
├── public/
│   ├── index.html          # Customer mobile upload UI
│   └── admin.html          # Web fallback admin panel
├── run_windows.bat         # 1-click launcher (Windows)
└── run_linux.sh            # 1-click launcher (Linux/macOS)
```

## License

MIT — free for anyone to use, modify, and self-host.

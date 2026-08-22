import sys
import os
import threading

BACKEND_HOST = os.getenv("BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(os.getenv("PORT", "8000"))


def start_backend():
    import uvicorn
    uvicorn.run("server:app", host=BACKEND_HOST, port=BACKEND_PORT, log_level="warning")


def launch_gui():
    # Lazily import PySide6 so the server can still run headless if it's missing.
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
        QLineEdit, QGroupBox, QMessageBox,
    )
    from PySide6.QtCore import QTimer, Qt
    import requests

    class KioskAdminGUI(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Self-Print Kiosk Admin & Tunnel Manager")
            self.resize(900, 600)
            self.tunnel_process = None
            self.init_ui()

            self.timer = QTimer()
            self.timer.timeout.connect(self.load_orders)
            self.timer.start(3000)

        def init_ui(self):
            main_widget = QWidget()
            layout = QVBoxLayout()

            top_group = QGroupBox("⚙️ Shop Pricing & Settings")
            top_layout = QHBoxLayout()
            self.bw_input = QLineEdit("2.0")
            self.color_input = QLineEdit("10.0")
            self.upi_input = QLineEdit("shopowner@upi")
            save_btn = QPushButton("💾 Save Settings")
            save_btn.clicked.connect(self.save_settings)
            top_layout.addWidget(QLabel("B&W Rate (₹):"))
            top_layout.addWidget(self.bw_input)
            top_layout.addWidget(QLabel("Color Rate (₹):"))
            top_layout.addWidget(self.color_input)
            top_layout.addWidget(QLabel("UPI VPA:"))
            top_layout.addWidget(self.upi_input)
            top_layout.addWidget(save_btn)
            top_group.setLayout(top_layout)
            layout.addWidget(top_group)

            tunnel_group = QGroupBox("🌐 Public Cloudflare Access")
            tunnel_layout = QHBoxLayout()
            self.tunnel_status = QLabel("Status: Local Only")
            self.start_tunnel_btn = QPushButton("🚀 Start Free Cloudflare URL")
            self.start_tunnel_btn.clicked.connect(self.toggle_tunnel)
            tunnel_layout.addWidget(self.tunnel_status)
            tunnel_layout.addWidget(self.start_tunnel_btn)
            tunnel_group.setLayout(tunnel_layout)
            layout.addWidget(tunnel_group)

            self.table = QTableWidget()
            self.table.setColumnCount(7)
            self.table.setHorizontalHeaderLabels(["Order ID", "File", "Pages", "Amount", "Paid", "Status", "Action"])
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            layout.addWidget(self.table)

            main_widget.setLayout(layout)
            self.setCentralWidget(main_widget)
            self.load_settings()

        def toggle_tunnel(self):
            if self.tunnel_process is None:
                try:
                    self.tunnel_process = subprocess.Popen(
                        ["npx", "cloudflared", "tunnel", "--url", f"http://localhost:{BACKEND_PORT}"],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    )
                    self.tunnel_status.setText("Status: Starting Tunnel (check console for public URL)...")
                    self.start_tunnel_btn.setText("🛑 Stop Tunnel")
                except Exception as e:
                    QMessageBox.critical(self, "Error", f"Failed to start Cloudflare tunnel: {e}")
            else:
                self.tunnel_process.terminate()
                self.tunnel_process = None
                self.tunnel_status.setText("Status: Local Only")
                self.start_tunnel_btn.setText("🚀 Start Free Cloudflare URL")

        def load_settings(self):
            try:
                r = requests.get(f"http://{BACKEND_HOST}:{BACKEND_PORT}/api/settings", timeout=2)
                if r.status_code == 200:
                    data = r.json()
                    self.bw_input.setText(data.get("bw_price", "2.0"))
                    self.color_input.setText(data.get("color_price", "10.0"))
                    self.upi_input.setText(data.get("upi_id", "shopowner@upi"))
            except Exception:
                pass

        def save_settings(self):
            payload = {
                "bw_price": self.bw_input.text(),
                "color_price": self.color_input.text(),
                "upi_id": self.upi_input.text(),
            }
            try:
                requests.post(f"http://{BACKEND_HOST}:{BACKEND_PORT}/api/settings", json=payload, timeout=2)
                QMessageBox.information(self, "Success", "Settings saved successfully!")
            except Exception as e:
                QMessageBox.critical(self, "Error", str(e))

        def load_orders(self):
            try:
                r = requests.get(f"http://{BACKEND_HOST}:{BACKEND_PORT}/api/orders", timeout=2)
                if r.status_code == 200:
                    orders = r.json()
                    self.table.setRowCount(len(orders))
                    for row, order in enumerate(orders):
                        self.table.setItem(row, 0, QTableWidgetItem(order["id"]))
                        self.table.setItem(row, 1, QTableWidgetItem(order["filename"]))
                        self.table.setItem(row, 2, QTableWidgetItem(str(order["pages"])))
                        self.table.setItem(row, 3, QTableWidgetItem(f"₹ {order['cost']}"))
                        self.table.setItem(row, 4, QTableWidgetItem(order["payment_status"]))
                        self.table.setItem(row, 5, QTableWidgetItem(order["print_status"]))
                        print_btn = QPushButton("🖨️ Print Now")
                        print_btn.clicked.connect(lambda checked, oid=order["id"]: self.trigger_print(oid))
                        self.table.setCellWidget(row, 6, print_btn)
            except Exception:
                pass

        def trigger_print(self, order_id):
            try:
                r = requests.post(f"http://{BACKEND_HOST}:{BACKEND_PORT}/api/orders/{order_id}/print", timeout=5)
                if r.json().get("success"):
                    QMessageBox.information(self, "Success", f"Sent order {order_id} to printer!")
                    self.load_orders()
                else:
                    QMessageBox.warning(self, "Failed", "Printer execution failed.")
            except Exception as e:
                QMessageBox.critical(self, "Error", str(e))

    import subprocess
    app = QApplication(sys.argv)
    window = KioskAdminGUI()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    t = threading.Thread(target=start_backend, daemon=True)
    t.start()

    try:
        launch_gui()
    except Exception as e:
        print(f"[GUI] Could not launch desktop UI ({e}). Backend is still running at "
              f"http://{BACKEND_HOST}:{BACKEND_PORT}. Open public/index.html in a browser.")
        # Keep the process alive while the backend thread runs.
        try:
            while True:
                import time
                time.sleep(3600)
        except KeyboardInterrupt:
            pass

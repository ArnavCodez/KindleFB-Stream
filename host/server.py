"""
server.py — KindleFB-Stream TCP Server

The brain of the system. Runs on your laptop (or VPS later).

1. Renders the full 800x600 dashboard UI using renderer.py
2. Diffs the current frame against the previous frame
3. Sends only the changed pixel patches to the connected Kindle
4. Receives touch events and resolves them via hitbox.py
5. Periodically re-renders to update dynamic data (time, etc.)

Usage:
    python server.py
    python server.py --port 5555
    python server.py --port 5555 --data-url http://15.206.68.18:6620/Live_Data/bot_state.json

The server waits for a Kindle to connect, then begins streaming.
"""

import argparse
import json
import socket
import struct
import sys
import threading
import time
import traceback
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from renderer import (
    DashboardRenderer, BotState, Position,
    diff_frames, WIDTH, HEIGHT
)
from hitbox import HitboxManager

# ── Protocol Constants (must match fbstream.h) ────────────────
CMD_PATCH = 0x01
CMD_FULL_REFRESH = 0x02
CMD_FULL_FRAME = 0x03
CMD_REBOOT = 0x04
CMD_PING = 0xFF

EVT_TAP = 0x01
EVT_SWIPE = 0x02
EVT_BATTERY = 0xFE
EVT_PONG = 0xFF

# ── Server Configuration ─────────────────────────────────────
DEFAULT_PORT = 5555
RENDER_INTERVAL = 5.0       # Seconds between re-renders
PING_INTERVAL = 30.0        # Seconds between keepalive pings
FULL_REFRESH_EVERY = 100    # Full e-ink flash every N updates

REBOOT_REQUESTED = False
FORCE_FULL_REFRESH = False

GLOBAL_RENDERER = None
GLOBAL_HITBOX_MGR = None
GLOBAL_RENDER_EVENT = None
GLOBAL_KINDLE_CONNECTIONS = 0


TASKS_FILE = "tasks.json"


TICKERS_FILE = "tickers.json"

def save_tickers():
    if GLOBAL_RENDERER:
        try:
            import json
            with open(TICKERS_FILE, 'w') as f:
                json.dump(GLOBAL_RENDERER.state.tickers_config, f)
        except Exception as e:
            print(f"Error saving tickers: {e}")

def load_tickers():
    if GLOBAL_RENDERER:
        try:
            import os
            import json
            if os.path.exists(TICKERS_FILE):
                with open(TICKERS_FILE, 'r') as f:
                    GLOBAL_RENDERER.state.tickers_config = json.load(f)
        except Exception as e:
            print(f"Error loading tickers: {e}")

def save_tasks():
    if GLOBAL_RENDERER:
        try:
            with open(TASKS_FILE, 'w') as f:
                json.dump(GLOBAL_RENDERER.state.tasks, f)
        except Exception as e:
            print(f"Error saving tasks: {e}")

def load_tasks():
    if GLOBAL_RENDERER:
        try:
            import os
            if os.path.exists(TASKS_FILE):
                with open(TASKS_FILE, 'r') as f:
                    GLOBAL_RENDERER.state.tasks = json.load(f)
                    GLOBAL_RENDERER.state.tasks.sort(key=lambda x: x[1])
        except Exception as e:
            print(f"Error loading tasks: {e}")


HARDWARE_FILE = "hardware.json"

def save_hardware():
    if GLOBAL_RENDERER:
        try:
            import json
            with open(HARDWARE_FILE, 'w') as f:
                json.dump({
                    "dead_x": GLOBAL_RENDERER.state.dead_x,
                    "dead_y": GLOBAL_RENDERER.state.dead_y
                }, f)
        except Exception as e:
            print(f"Error saving hardware: {e}")

def load_hardware():
    if GLOBAL_RENDERER:
        try:
            import os, json
            if os.path.exists(HARDWARE_FILE):
                with open(HARDWARE_FILE, 'r') as f:
                    data = json.load(f)
                    GLOBAL_RENDERER.state.dead_x = data.get("dead_x", [])
                    GLOBAL_RENDERER.state.dead_y = data.get("dead_y", [])
        except Exception as e:
            print(f"Error loading hardware: {e}")


SETTINGS_FILE = "bot_settings.json"

def save_settings():
    if GLOBAL_RENDERER:
        try:
            import json
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(GLOBAL_RENDERER.state.settings, f)
        except Exception as e:
            print(f"Error saving settings: {e}")

def load_settings():
    if GLOBAL_RENDERER:
        try:
            import os, json
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r') as f:
                    data = json.load(f)
                    GLOBAL_RENDERER.state.settings.update(data)
        except Exception as e:
            print(f"Error loading settings: {e}")

class DashboardHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/tickers':
            # Return current tickers as JSON
            tickers = []
            if GLOBAL_RENDERER:
                state = GLOBAL_RENDERER.state
                prices_map = {n: p for (n, p, _) in state.markets_data}
                for i, (name, symbol) in enumerate(state.tickers_config):
                    price = prices_map.get(name, '...')
                    tickers.append({"id": i, "name": name, "symbol": symbol, "price": price})
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(tickers).encode())
            return
        if self.path == '/tasks':
            # Return current tasks as JSON
            tasks = []
            if GLOBAL_RENDERER:
                for i, item in enumerate(GLOBAL_RENDERER.state.tasks):
                    text, done = item
                    tasks.append({"id": i, "text": text, "done": done})
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(tasks).encode())
            return
        if self.path == '/hitboxes':
            # Return current hitbox map as JSON for web overlay
            boxes = []
            if GLOBAL_HITBOX_MGR:
                for b in GLOBAL_HITBOX_MGR._boxes:
                    boxes.append({"name": b.name, "x": b.x, "y": b.y, "w": b.w, "h": b.h})
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(boxes).encode())
            return
        if self.path == '/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({"connected": GLOBAL_KINDLE_CONNECTIONS > 0}).encode())
            return

        if self.path.startswith('/dashboard.png'):
            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            if GLOBAL_RENDERER:
                from PIL import ImageOps
                import io
                img = GLOBAL_RENDERER.render()
                if GLOBAL_RENDERER.state.dead_x or GLOBAL_RENDERER.state.dead_y:
                    img = GLOBAL_RENDERER._apply_dead_pixel_correction(img)
                if getattr(GLOBAL_RENDERER.state, 'dark_mode', False):
                    img = ImageOps.invert(img.convert("L"))
                buf = io.BytesIO()
                img.save(buf, format='PNG')
                self.wfile.write(buf.getvalue())
            return

        if self.path == '/settings/ticker_interval':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({"interval": getattr(GLOBAL_RENDERER.state, 'ticker_update_interval', 300)}).encode())
            return
            
        # Fall through to default static file serving
        super().do_GET()

    def do_POST(self):
        global REBOOT_REQUESTED, FORCE_FULL_REFRESH
        if self.path == '/restart':
            REBOOT_REQUESTED = True
            if GLOBAL_RENDER_EVENT:
                GLOBAL_RENDER_EVENT.set()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Rebooting Kindle...")
            return
            
        if self.path == '/upload_photo':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                b64 = data.get('image', '')
                if b64.startswith('data:image'):
                    b64 = b64.split(',')[1]
                
                import base64
                img_data = base64.b64decode(b64)
                with open("photo.png", "wb") as f:
                    f.write(img_data)
                print("[Web] Photo uploaded and saved.")
                
                if GLOBAL_RENDERER:
                    GLOBAL_RENDERER.current_page = 5
                    if GLOBAL_HITBOX_MGR:
                        GLOBAL_HITBOX_MGR.clear()
                        _register_hitboxes(GLOBAL_HITBOX_MGR, GLOBAL_RENDERER)
                    FORCE_FULL_REFRESH = True
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web upload_photo error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return
            
        if self.path == '/tap':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                x = int(data.get('x', 0))
                y = int(data.get('y', 0))
                print(f"[Web] TAP at ({x}, {y})")
                if GLOBAL_HITBOX_MGR:
                    GLOBAL_HITBOX_MGR.resolve(x, y)
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"OK")
            except Exception as e:
                print(f"Web tap error: {e}")
            return
            
        if self.path == '/add_task':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                task_text = data.get('task', '').strip()
                if task_text and GLOBAL_RENDERER:
                    GLOBAL_RENDERER.state.tasks.append((task_text, False))
                    GLOBAL_RENDERER.state.tasks.sort(key=lambda x: x[1])
                    save_tasks()
                    print(f"[Web] Added task: {task_text}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web task error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        if self.path == '/edit_task':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                idx = int(data.get('id', -1))
                new_text = data.get('text', '').strip()
                if GLOBAL_RENDERER and 0 <= idx < len(GLOBAL_RENDERER.state.tasks):
                    _, done = GLOBAL_RENDERER.state.tasks[idx]
                    GLOBAL_RENDERER.state.tasks[idx] = (new_text, done)
                    save_tasks()
                    print(f"[Web] Edited task {idx}: {new_text}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web edit_task error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        if self.path == '/delete_task':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                idx = int(data.get('id', -1))
                if GLOBAL_RENDERER and 0 <= idx < len(GLOBAL_RENDERER.state.tasks):
                    removed = GLOBAL_RENDERER.state.tasks.pop(idx)
                    save_tasks()
                    print(f"[Web] Deleted task {idx}: {removed[0]}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web delete_task error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        
        
        if self.path == '/get_hardware':
            if GLOBAL_RENDERER:
                self._json_response({
                    "dead_x": GLOBAL_RENDERER.state.dead_x,
                    "dead_y": GLOBAL_RENDERER.state.dead_y
                })
            return
            
        
        if self.path == '/get_bot_settings':
            if GLOBAL_RENDERER:
                self._json_response(GLOBAL_RENDERER.state.settings)
            return
            
        if self.path == '/save_bot_settings':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                if GLOBAL_RENDERER:
                    GLOBAL_RENDERER.state.settings.update(data)
                    save_settings()
                    if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        if self.path == '/add_dead':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                axis = data.get('axis', 'x')
                val = int(data.get('val', -1))
                if val >= 0 and GLOBAL_RENDERER:
                    if axis == 'x':
                        if val not in GLOBAL_RENDERER.state.dead_x:
                            GLOBAL_RENDERER.state.dead_x.append(val)
                    else:
                        if val not in GLOBAL_RENDERER.state.dead_y:
                            GLOBAL_RENDERER.state.dead_y.append(val)
                    save_hardware()
                    if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return
            
        if self.path == '/preview_calibration':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                axis = data.get('axis', '')
                val = data.get('val', '')
                if val == '':
                    val = -1
                else:
                    val = int(val)
                    
                if GLOBAL_RENDERER:
                    if axis == 'x':
                        GLOBAL_RENDERER.state.preview_x = val
                        GLOBAL_RENDERER.state.preview_y = -1
                    elif axis == 'y':
                        GLOBAL_RENDERER.state.preview_y = val
                        GLOBAL_RENDERER.state.preview_x = -1
                    else:
                        GLOBAL_RENDERER.state.preview_x = -1
                        GLOBAL_RENDERER.state.preview_y = -1
                    if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        if self.path == '/clear_hardware':
            if GLOBAL_RENDERER:
                GLOBAL_RENDERER.state.dead_x = []
                GLOBAL_RENDERER.state.dead_y = []
                save_hardware()
                if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            return

        if self.path == '/toggle_dark_mode':
            if GLOBAL_RENDERER:
                GLOBAL_RENDERER.state.dark_mode = not GLOBAL_RENDERER.state.dark_mode
                print(f"[Web] Toggled dark mode: {GLOBAL_RENDERER.state.dark_mode}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok", "dark_mode": GLOBAL_RENDERER.state.dark_mode})
            return

        if self.path == '/toggle_task':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                idx = int(data.get('id', -1))
                if GLOBAL_RENDERER and 0 <= idx < len(GLOBAL_RENDERER.state.tasks):
                    text, done = GLOBAL_RENDERER.state.tasks[idx]
                    GLOBAL_RENDERER.state.tasks[idx] = (text, not done)
                    save_tasks()
                    print(f"[Web] Toggled task {idx}: done={not done}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web toggle_task error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return
            
        if self.path == '/tickers':
            if GLOBAL_RENDERER:
                res = []
                # Create a dict of name -> price from markets_data
                prices = {t[0]: t[1] for t in GLOBAL_RENDERER.state.markets_data}
                
                for i, (n, s) in enumerate(GLOBAL_RENDERER.state.tickers_config):
                    price_str = prices.get(n, "Waiting...")
                    res.append({"id": i, "name": n, "symbol": s, "price": price_str})
                self._json_response(res)
            else:
                self._json_response([])
            return

        if self.path == '/add_ticker':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                name = data.get('name', '').strip()
                symbol = data.get('symbol', '').strip()
                if name and symbol and GLOBAL_RENDERER:
                    GLOBAL_RENDERER.state.tickers_config.append((name, symbol))
                    save_tickers()
                    GLOBAL_RENDERER.state.force_scraper_wake = True
                    print(f"[Web] Added ticker: {name} ({symbol})")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web add_ticker error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        if self.path == '/delete_ticker':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                idx = int(data.get('id', -1))
                if GLOBAL_RENDERER and 0 <= idx < len(GLOBAL_RENDERER.state.tickers_config):
                    removed = GLOBAL_RENDERER.state.tickers_config.pop(idx)
                    save_tickers()
                    GLOBAL_RENDERER.state.force_scraper_wake = True
                    print(f"[Web] Deleted ticker {idx}: {removed[0]}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web delete_ticker error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return
            

        if self.path == '/settings/ticker_interval':
            content_length = int(self.headers['Content-Length'])
            try:
                data = json.loads(self.rfile.read(content_length))
                val = int(data.get('interval', 300))
                if GLOBAL_RENDERER:
                    GLOBAL_RENDERER.state.ticker_update_interval = max(10, min(3600, val))
                self._json_response({"status": "ok"})
            except Exception as e:
                print(f"Web set_interval error: {e}")
                self._json_response({"status": "error", "msg": str(e)}, 500)
            return

        self.send_response(404)
        self.end_headers()

    def _json_response(self, data, code=200):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

def start_dashboard_server():
    try:
        httpd = ReusableHTTPServer(('', 8080), DashboardHandler)
        httpd.serve_forever()
    except Exception as e:
        print(f"Dashboard server failed: {e}")


class KindleConnection:
    """Manages a single connected Kindle client."""

    def __init__(self, conn: socket.socket, addr: tuple,
                 renderer: DashboardRenderer, hitbox_mgr: HitboxManager):
        self.conn = conn
        self.addr = addr
        self.renderer = renderer
        self.hitbox_mgr = hitbox_mgr
        self.running = True
        self.running = True
        self.battery_level = -1
        self.update_count = 0
        self.prev_frame: bytes = b'\xff' * (WIDTH * HEIGHT)  # Start with white
        self.render_event = GLOBAL_RENDER_EVENT if GLOBAL_RENDER_EVENT else threading.Event()

        # Lock for thread-safe socket writes
        self.send_lock = threading.Lock()
        self._last_full_frame = 0.0  # Rate-limit full frame sends

    def send_cmd(self, data: bytes):
        """Thread-safe send."""
        with self.send_lock:
            try:
                self.conn.sendall(data)
            except (BrokenPipeError, ConnectionResetError, OSError, socket.timeout) as e:
                print(f"[TX Error] {e}")
                self.running = False
                try: self.conn.close()
                except: pass
                raise e

    def send_full_frame(self, frame_bytes: bytes):
        """Send CMD_FULL_FRAME (480,001 bytes)."""
        header = struct.pack("<B", CMD_FULL_FRAME)
        self.send_cmd(header + frame_bytes)
        self.update_count += 1
        print(f"[TX] Full frame sent ({len(frame_bytes)} bytes)")

    def send_patch(self, x: int, y: int, w: int, h: int, pixels: bytes):
        """Send CMD_PATCH with dirty rectangle."""
        header = struct.pack("<BHHHH", CMD_PATCH, x, y, w, h)
        self.send_cmd(header + pixels)

    def send_full_refresh(self):
        """Send a black frame then a white frame to manually flash the screen and clear ghosting."""
        black_frame = bytes([0x00] * (WIDTH * HEIGHT))
        white_frame = bytes([0xFF] * (WIDTH * HEIGHT))
        
        self.send_full_frame(black_frame)
        time.sleep(0.15)
        self.send_full_frame(white_frame)
        time.sleep(0.15)
        print("[TX] Server-side deep flash triggered (anti-ghosting)")

    def send_ping(self):
        """Send CMD_PING keepalive."""
        self.send_cmd(struct.pack("<B", CMD_PING))

    def render_and_stream(self):
        """
        Render the current UI state, diff against previous frame,
        and send patches to the Kindle.
        """
        # Rebuild hitboxes dynamically before render to capture added/removed tasks
        self.hitbox_mgr.clear()
        _register_hitboxes(self.hitbox_mgr, self.renderer)

        new_frame = self.renderer.render_bytes()

        global FORCE_FULL_REFRESH
        # Check if we need a periodic full refresh (anti-ghosting) or if forced
        if FORCE_FULL_REFRESH or (self.update_count > 0 and self.update_count % FULL_REFRESH_EVERY == 0):
            # Rate-limit full frames to prevent EPDC deadlock from rapid taps
            now = time.time()
            if now - self._last_full_frame < 1.0:
                # Too soon — just send as a patch instead
                FORCE_FULL_REFRESH = False
            else:
                self.send_full_refresh()
                self.send_full_frame(new_frame)
                self.prev_frame = new_frame
                FORCE_FULL_REFRESH = False
                self._last_full_frame = now
                return

        # Diff the frames
        patches = diff_frames(self.prev_frame, new_frame)

        if not patches:
            return  # Nothing changed

        total_bytes = 0
        for x, y, w, h, pixels in patches:
            self.send_patch(x, y, w, h, pixels)
            total_bytes += len(pixels)
            self.update_count += 1

        self.prev_frame = new_frame
        print(f"[TX] {len(patches)} patch(es), {total_bytes} bytes total")

    def handle_events(self):
        """
        Listen for events from the Kindle (touch, battery, pong).
        Runs in a separate thread.
        """
        global FORCE_FULL_REFRESH
        while self.running:
            try:
                # Read event type (1 byte)
                data = self.conn.recv(1)
                if not data:
                    print("[RX] Connection closed")
                    self.running = False
                    break

                evt_type = data[0]

                if evt_type == EVT_TAP:
                    # Read x(2) + y(2) = 4 bytes
                    payload = self._recv_exact(4)
                    if payload is None:
                        break
                    x, y = struct.unpack("<HH", payload)
                    print(f"[RX] TAP at ({x}, {y})")
                    self.hitbox_mgr.resolve(x, y)
                    self.render_event.set()

                elif evt_type == EVT_SWIPE:
                    payload = self._recv_exact(8)
                    if payload is None:
                        break
                    x1, y1, x2, y2 = struct.unpack("<HHHH", payload)
                    direction = self.hitbox_mgr.resolve_swipe(x1, y1, x2, y2)
                    if direction:
                        self._handle_swipe(direction)
                        self.render_event.set()

                elif evt_type == EVT_BATTERY:
                    payload = self._recv_exact(1)
                    if payload is None:
                        break
                    self.battery_level = payload[0]
                    self.renderer.state.battery = self.battery_level
                    print(f"[RX] Battery: {self.battery_level}%")

                elif evt_type == EVT_PONG:
                    pass  # Keepalive acknowledged

                else:
                    print(f"[RX] Unknown event: 0x{evt_type:02X}")

            except (socket.timeout, TimeoutError):
                continue
            except (ConnectionResetError, OSError) as e:
                print(f"[RX Error] {e}")
                self.running = False
                break

    def _recv_exact(self, n: int) -> bytes | None:
        """Receive exactly n bytes."""
        data = b""
        while len(data) < n:
            chunk = self.conn.recv(n - len(data))
            if not chunk:
                self.running = False
                return None
            data += chunk
        return data

    def _handle_swipe(self, direction: str):
        """Handle page navigation via swipe."""
        global FORCE_FULL_REFRESH
        old_page = self.renderer.current_page
        if direction == "left":
            self.renderer.current_page = min(3, self.renderer.current_page + 1)
        elif direction == "right":
            self.renderer.current_page = max(0, self.renderer.current_page - 1)
            
        if self.renderer.current_page != old_page:
            self._rebuild_hitboxes()
            FORCE_FULL_REFRESH = True
            print(f"[NAV] Switched to page {self.renderer.current_page}")

    def _rebuild_hitboxes(self):
        """Rebuild hitbox map after page change."""
        self.hitbox_mgr.clear()
        _register_hitboxes(self.hitbox_mgr, self.renderer)

    def run(self):
        """Main connection loop."""
        print(f"\n{'='*50}")
        print(f"Kindle connected from {self.addr}")
        print(f"{'='*50}\n")

        # Register hitboxes for initial page
        _register_hitboxes(self.hitbox_mgr, self.renderer)

        # Start event listener thread
        evt_thread = threading.Thread(target=self.handle_events, daemon=True)
        evt_thread.start()

        # Initial deep flash and full frame sync
        self.send_full_refresh()
        initial_frame = self.renderer.render_bytes()
        self.send_full_frame(initial_frame)
        self.prev_frame = initial_frame
        self._last_full_frame = time.time()

        # Main render loop
        last_ping = time.time()
        last_deep_clean = time.time()

        global REBOOT_REQUESTED, FORCE_FULL_REFRESH
        while self.running:
            try:
                if REBOOT_REQUESTED:
                    print("[Server] Sending REBOOT command to Kindle...")
                    with self.send_lock:
                        self.conn.sendall(bytes([CMD_REBOOT]))
                    REBOOT_REQUESTED = False
                    self.running = False
                    break

                self.render_and_stream()
                self.render_event.clear()

                now = time.time()
                # Periodic ping
                if now - last_ping > PING_INTERVAL:
                    self.send_ping()
                    last_ping = now

                # Every 5 mins, do a deep full flash to clear any accumulated ghosting
                if now - last_deep_clean > 300.0:
                    FORCE_FULL_REFRESH = True
                    self.render_event.set()
                    last_deep_clean = now

                self.render_event.wait(timeout=RENDER_INTERVAL)

            except KeyboardInterrupt:
                print("\n[Server] Interrupted")
                self.running = False
            except Exception as e:
                print(f"[Error] {e}")
                traceback.print_exc()
                self.running = False

        self.conn.close()
        print(f"[Server] Kindle {self.addr} disconnected")


# ── Hitbox Registration ───────────────────────────────────────

def _register_hitboxes(hm: HitboxManager, renderer: DashboardRenderer):
    """Register hitboxes for the current page's interactive elements."""
    hm.clear()

    def make_nav_handler(page_idx):
        def handler(name, x, y):
            global FORCE_FULL_REFRESH
            if renderer.current_page != page_idx:
                renderer.current_page = page_idx
                hm.clear()
                _register_hitboxes(hm, renderer)
                FORCE_FULL_REFRESH = True
                print(f"[NAV] Tapped {name} → page {page_idx}")
        return handler

    # If in full-screen photo mode, tap anywhere to exit back to apps page
    if renderer.current_page == 5:
        hm.register("photo_exit", 0, 0, WIDTH, HEIGHT, make_nav_handler(4))
        return

    # Navigation bar buttons (always present)
    nav_y = HEIGHT - 55
    plus_w = 55
    btn_w = (WIDTH - plus_w) // 4

    labels = ["nav_overview", "nav_markets", "nav_helm", "nav_tasks"]
    for i, name in enumerate(labels):
        hm.register(name, i * btn_w, nav_y, btn_w, 55, make_nav_handler(i))
    hm.register("nav_apps", 4 * btn_w, nav_y, plus_w, 55, make_nav_handler(4))

    # Page-specific hitboxes

    if renderer.current_page == 3:
        import textwrap
        content_top = 48
        task_y = content_top + 50
        visible_tasks = renderer.state.tasks[renderer.state.task_scroll_offset:]

        for idx_offset, (text, done) in enumerate(visible_tasks):
            actual_idx = renderer.state.task_scroll_offset + idx_offset
            
            lines = textwrap.wrap(text, width=45)
            line_height = 40
            box_height = max(70, len(lines) * line_height + 20)

            if task_y + box_height > 600 - 90:
                def make_scroll_down():
                    def handler(name, x, y):
                        global FORCE_FULL_REFRESH
                        FORCE_FULL_REFRESH = True
                        renderer.state.task_scroll_offset += 1
                        print("[TASK] Scrolled DOWN")
                    return handler
                hm.register("scroll_down", 670, 600 - 160, 80, 80, make_scroll_down())
                break

            def make_task_toggle(task_idx):
                def handler(name, x, y):
                    global FORCE_FULL_REFRESH
                    FORCE_FULL_REFRESH = True
                    if task_idx < len(renderer.state.tasks):
                        t, d = renderer.state.tasks[task_idx]
                        renderer.state.tasks[task_idx] = (t, not d)
                        renderer.state.tasks.sort(key=lambda x: x[1])
                        save_tasks()
                        print(f"[TASK] Toggled task {task_idx}: done={not d}")
                return handler

            hm.register(f"task_{actual_idx}", 20, task_y, 740, box_height, make_task_toggle(actual_idx))
            task_y += box_height + 15

        if renderer.state.task_scroll_offset > 0:
            def make_scroll_up():
                def handler(name, x, y):
                    global FORCE_FULL_REFRESH
                    FORCE_FULL_REFRESH = True
                    renderer.state.task_scroll_offset = max(0, renderer.state.task_scroll_offset - 1)
                    print("[TASK] Scrolled UP")
                return handler
            hm.register("scroll_up", 670, content_top + 20, 80, 80, make_scroll_up())

    elif renderer.current_page == 4:
        # APPS page: Photo Frame button
        hm.register("app_photo", 40, 100, 160, 120, make_nav_handler(5))
        
        def toggle_dark_mode_handler(name, x, y):
            global FORCE_FULL_REFRESH
            FORCE_FULL_REFRESH = True
            renderer.state.dark_mode = not renderer.state.dark_mode
            print(f"[UI] Toggled Dark Mode: {renderer.state.dark_mode}")
        

        hm.register("toggle_dark", 240, 100, 160, 120, toggle_dark_mode_handler)
        hm.register("app_calib", 440, 100, 160, 120, make_nav_handler(6))
    elif renderer.current_page == 5:
        # Photo mode exit
        hm.register("photo_exit", 0, 0, 80, 40, make_nav_handler(4))
    elif renderer.current_page == 6:
        # Calibration exit
        hm.register("calib_exit", 0, 0, 80, 40, make_nav_handler(4))


# ── Data Loading ──────────────────────────────────────────────


def load_bot_state_from_json(state: BotState, data: dict):
    """Populate BotState from bot_state.json structure."""
    state.nifty_ltp = data.get("nifty_ltp", 0.0)
    
    state.session_pnl = data.get("session_pnl", 0.0)
    state.unrealized_pnl = data.get("unrealized_pnl", 0.0)

    st = data.get("supertrend", {})
    state.supertrend_dir = st.get("direction", "—")
    state.supertrend_val = st.get("value", 0.0)
    state.last_update = data.get("last_update", "")

    state.positions = []
    for key, pos_data in data.get("current_positions", {}).items():
        state.positions.append(Position(
            leg=key,
            symbol=pos_data.get("symbol", ""),
            qty=pos_data.get("qty", 0),
            entry=pos_data.get("entry_price", 0.0),
            ltp=pos_data.get("ltp", 0.0),
            pnl=pos_data.get("pnl", 0.0)
        ))



def load_demo_data(state: BotState):
    """Load hardcoded demo data matching the original HTML mockup."""
    state.nifty_ltp = 23767.45
    state.nifty_change = 112.30
    state.nifty_change_pct = 0.47
    state.session_pnl = 22980.73
    state.unrealized_pnl = 5369.0
    state.supertrend_dir = "BULLISH"
    state.supertrend_val = 23708.04
    state.last_update = "10:36:25"
    state.battery = 82
    state.wifi_ok = True
    state.weather_temp = "31°C"
    state.weather_city = "Patiala"
    state.weather_aqi = "AQI 42"

    state.positions = [
        Position("Main", "NIFTY28JUL2623700PE", 130, 115.00, 72.15, 5570.50),
        Position("Hedge", "NIFTY28JUL2622950PE", 130, 6.00, 4.45, -201.50),
    ]

    state.tasks = [
        ("Verify ESP32 charging relay thresholds (20% - 80%)", False),
        ("Review HELM VPS logs for weekend roll-over logic", False),
        ("Calculate weekly options theta decay for NIFTY", True),
        ("Compile ARM C++ binary (fbstream_client) for Kindle", True),
    ]


# ── Data Fetching Thread ─────────────────────────────────────

def data_fetch_loop(state: BotState, _data_url: str | None, _interval: float = 10.0):
    """
    Periodically fetch fresh data from the configured VPS endpoint.
    """
    import urllib.request

    while True:
        data_url = state.settings.get('helm_url', 'http://15.207.111.49:6620/Live_Data/bot_state.json')
        interval = state.settings.get('helm_interval', 10.0)
        
        if not data_url:
            load_demo_data(state)
            time.sleep(interval)
            continue

        try:
            req = urllib.request.Request(data_url, headers={"User-Agent": "KindleFB-Stream/0.1"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode())
                load_bot_state_from_json(state, data)
                print(f"[Data] Updated from VPS ({len(data)} keys)")
        except Exception as e:
            print(f"[Data] Fetch error: {e}")

        # Slow down updates during aftermarket hours
        from datetime import datetime, timedelta
        ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
        is_after_market = ist_now.hour >= 16 or ist_now.hour < 9 or (ist_now.hour == 15 and ist_now.minute >= 45)
        
        actual_interval = 300.0 if is_after_market else interval
        time.sleep(actual_interval)


# ── Google Finance Scraper Thread ──────────────────────────────

def weather_scraper_loop(state):
    import urllib.request
    import json
    import time
    while True:
        try:
            weather_url = "https://api.open-meteo.com/v1/forecast?latitude=30.3398&longitude=76.3869&current=temperature_2m,is_day,weather_code"
            weather_req = urllib.request.urlopen(weather_url, timeout=10)
            weather_data = json.loads(weather_req.read().decode())
            current = weather_data['current']
            
            temp = current['temperature_2m']
            is_day = current['is_day'] == 1
            code = current['weather_code']
            
            if code == 0:
                icon = "sun" if is_day else "moon"
            elif code in (1, 2):
                icon = "partly_cloudy_day" if is_day else "partly_cloudy_night"
            elif code == 3 or code in (45, 48):
                icon = "cloud"
            elif code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
                icon = "rain" if is_day else "rain_night"
            elif code >= 71 and code <= 77:
                icon = "snow"
            elif code >= 95:
                icon = "storm"
            else:
                icon = "cloud"

            state.weather_temp = f"{temp:.1f}°C"
            state.weather_city = "Patiala"
            state.weather_icon = icon

            aqi_req = urllib.request.urlopen("https://air-quality-api.open-meteo.com/v1/air-quality?latitude=30.3398&longitude=76.3869&current=european_aqi", timeout=10)
            aqi_data = json.loads(aqi_req.read().decode())
            aqi = aqi_data['current']['european_aqi']
            state.weather_aqi = f"AQI {aqi}"
            
            print(f"[Weather] Patiala: {temp}°C, {icon}, AQI {aqi}")
        except Exception as e:
            print(f"[Weather] Error updating weather: {e}")
        
        # Update once every 30 minutes
        time.sleep(1800)

def markets_scraper_loop(state: BotState):
    """
    Periodically scrape live stock prices from Google Finance.
    """
    import requests
    from bs4 import BeautifulSoup
    import random
    import time

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    
    while True:
        new_data = []
        # Copy the current config so it can be safely iterated
        current_tickers = list(state.tickers_config)
        
        for name, ticker in current_tickers:
            if ticker == "USD-INR":
                try:
                    r = requests.get('https://api.exchangerate-api.com/v4/latest/USD', timeout=10)
                    price = f"{r.json()['rates']['INR']:.2f}"
                    new_data.append((name, price, "LIVE"))
                    print(f"[Markets] {name}: {price}")
                except Exception as e:
                    print(f"[Markets] API error for USD INR: {e}")
                    new_data.append((name, "ERR", "ERR"))
                time.sleep(1)
                continue

            url = f"https://www.google.com/finance/quote/{ticker}"
            try:
                resp = requests.get(url, headers=HEADERS, timeout=10)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Google changes classes periodically. Try both known classes.
                div = soup.find("div", class_="YMlKec fxKbKc")
                if not div:
                    div = soup.find("div", class_="N6SYTe")
                
                if div and div.text:
                    price = div.text.strip().replace('₹', '').replace('$', '')
                    new_data.append((name, price, "LIVE"))
                    print(f"[Markets] {name}: {price}")

                    if "NIFTY" in name.upper() and "50" in name:
                        try:
                            state.nifty_ltp = float(price.replace(',', ''))
                            # Attempt to get the change
                            import re
                            full_text = div.parent.parent.parent.text.encode('ascii', 'ignore').decode()
                            m = re.search(r'([+-]?[\d.]+)%\(([-+]?[\d,.]+)\)', full_text)
                            if m:
                                state.nifty_change_pct = float(m.group(1))
                                state.nifty_change = float(m.group(2).replace(',', ''))
                        except Exception as e:
                            print(f"[Markets] Error parsing NIFTY 50 details: {e}")
                else:
                    print(f"[Markets] Could not find price for {name}")
                    new_data.append((name, "N/A", "ERR"))
            except Exception as e:
                print(f"[Markets] Error fetching {name}: {e}")
                new_data.append((name, "ERR", "ERR"))
            
            # small delay between requests to avoid getting banned
            time.sleep(random.randint(2, 5))
            
        # Fetch GIFT Nifty from KotakNeo
        try:
            import re
            from bs4 import BeautifulSoup
            r = requests.get('https://www.kotakneo.com/indices/global-indices/gift-nifty/', headers=HEADERS, timeout=10)
            soup = BeautifulSoup(r.text, 'html.parser')
            text = soup.get_text(separator=' ')
            m = re.search(r'GIFT Nifty\s+([\d,.]+)\s+([+-]?[\d,.]+)\s*\(([-+]?[\d,.]+%)\)', text)
            if m:
                state.gift_nifty_price = m.group(1)
                c_val = float(m.group(2).replace(',', ''))
                arrow = "▲ +" if c_val >= 0 else "▼ "
                state.gift_nifty_change = f"{arrow}{m.group(2)} ({m.group(3)})"
            else:
                state.gift_nifty_price = "N/A"
                state.gift_nifty_change = "N/A"
        except Exception as e:
            print(f"[Markets] GIFT Nifty error: {e}")
            
        state.markets_data = new_data
        if GLOBAL_RENDER_EVENT:
            GLOBAL_RENDER_EVENT.set()
            
        # Loop based on configured interval
        elapsed = 0
        while elapsed < getattr(state, 'ticker_update_interval', 300):
            if getattr(state, 'force_scraper_wake', False):
                state.force_scraper_wake = False
                break
            time.sleep(1)
            elapsed += 1

def ping_scraper_loop(state: BotState):
    """
    Periodically fetch the server ping.
    """
    import subprocess
    import time
    import re
    while True:
        try:
            output = subprocess.check_output(["ping", "-c", "1", "-W", "1", "1.1.1.1"], text=True)
            m = re.search(r"time=([\d\.]+)\s*ms", output)
            if m:
                state.daemon_ping = f"{float(m.group(1)):.0f}ms"
            else:
                state.daemon_ping = "ERR"
        except:
            state.daemon_ping = "ERR"
        time.sleep(10)

# ── Main ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="KindleFB-Stream Server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"TCP port to listen on (default: {DEFAULT_PORT})")
    parser.add_argument("--data-url", type=str, default=None,
                        help="URL to fetch bot_state.json from (default: demo data)")
    parser.add_argument("--interval", type=float, default=RENDER_INTERVAL,
                        help=f"Render interval in seconds (default: {RENDER_INTERVAL})")
    args = parser.parse_args()

    print(r"""
  _  ___           _ _      _____ ____        ____  _
 | |/ (_)_ __   __| | | ___|  ___| __ )      / ___|| |_ _ __ ___  __ _ _ __ ___
 | ' /| | '_ \ / _` | |/ _ \ |_  |  _ \ ____\___ \| __| '__/ _ \/ _` | '_ ` _ \
 | . \| | | | | (_| | |  __/  _| | |_) |_____|__) | |_| | |  __/ (_| | | | | | |
 |_|\_\_|_| |_|\__,_|_|\___|_|   |____/     |____/ \__|_|  \___|\__,_|_| |_| |_|
    """)

    print(f"Server starting on port {args.port}")
    if args.data_url:
        print(f"Data source: {args.data_url}")
    else:
        print("Data source: DEMO MODE (hardcoded)")
    print(f"Render interval: {args.interval}s")
    print()

    global GLOBAL_RENDERER, GLOBAL_HITBOX_MGR, GLOBAL_RENDER_EVENT
    GLOBAL_RENDERER = DashboardRenderer()
    GLOBAL_HITBOX_MGR = HitboxManager()
    GLOBAL_RENDER_EVENT = threading.Event()

    # Load all persistent data
    load_settings()
    load_hardware()
    load_tasks()
    load_tickers()

    # Load initial data
    # Always start data fetch thread so we can stream dynamic URLs
    fetch_thread = threading.Thread(
        target=data_fetch_loop,
        args=(GLOBAL_RENDERER.state, args.data_url, args.interval),
        daemon=True
    )
    fetch_thread.start()

    # Start the integrated dashboard HTTP server on port 8080
    threading.Thread(target=start_dashboard_server, daemon=True).start()

    # Launch background scrapers
    threading.Thread(target=weather_scraper_loop, args=(GLOBAL_RENDERER.state,), daemon=True).start()
    threading.Thread(target=markets_scraper_loop, args=(GLOBAL_RENDERER.state,), daemon=True).start()
    threading.Thread(target=ping_scraper_loop, args=(GLOBAL_RENDERER.state,), daemon=True).start()

    # Set up TCP server
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        server_sock.bind(("0.0.0.0", args.port))
    except OSError as e:
        print(f"Failed to bind port {args.port}: {e}")
        sys.exit(1)

    server_sock.listen(1)
    print(f"Waiting for Kindle to connect on port {args.port}...")

    try:
        while True:
            conn, addr = server_sock.accept()

            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            conn.settimeout(10.0)

            client = KindleConnection(conn, addr, GLOBAL_RENDERER, GLOBAL_HITBOX_MGR)

            def client_runner():
                global GLOBAL_KINDLE_CONNECTIONS
                GLOBAL_KINDLE_CONNECTIONS += 1
                if GLOBAL_RENDERER:
                    GLOBAL_RENDERER.state.kindle_connected = GLOBAL_KINDLE_CONNECTIONS > 0
                if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                try:
                    client.run()
                except (ConnectionResetError, BrokenPipeError):
                    pass
                finally:
                    GLOBAL_KINDLE_CONNECTIONS -= 1
                    if GLOBAL_RENDERER:
                        GLOBAL_RENDERER.state.kindle_connected = GLOBAL_KINDLE_CONNECTIONS > 0
                    if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                    print(f"[Server] Kindle {addr} disconnected. Active: {GLOBAL_KINDLE_CONNECTIONS}")
                    
            # Run the client loop in a thread so main can accept new connections
            client_thread = threading.Thread(
                target=client_runner,
                daemon=True
            )
            client_thread.start()

            print("\nWaiting for next connection...")

    except KeyboardInterrupt:
        print("\n[Server] Shutting down")
    finally:
        server_sock.close()


if __name__ == "__main__":
    main()

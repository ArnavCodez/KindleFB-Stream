"""
renderer.py — UI Renderer for KindleFB-Stream

Renders the full 800x600 8-bit grayscale dashboard UI using Pillow.
The output is a raw bytes buffer (800*600 = 480,000 bytes) that can
be diffed against the previous frame and streamed to the Kindle.

This is where ALL visual design happens. The Kindle never sees fonts,
layouts, or CSS — it only receives pre-rendered pixel patches.

The renderer is designed to be page-based, matching the dashboard
layout from the original HTML mockup:
  Page 0: Overview (NIFTY + HELM summary + Weather)
  Page 1: Markets (ticker grid)
  Page 2: HELM (algo trading detail)
  Page 3: Tasks
  Page 4: Frame (picture mode)
"""

import time
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

# ── Constants ─────────────────────────────────────────────────
WIDTH = 800
HEIGHT = 600
BG_WHITE = 255
FG_BLACK = 0
FG_GRAY = 128
FG_LIGHT_GRAY = 200
FG_DARK_GRAY = 60

# ── Font Loading ──────────────────────────────────────────────
# We use Pillow's built-in default font as a fallback, but for
# the real deployment you should bundle a monospace .ttf font
# in a fonts/ directory and load it here.

def _load_font(size: int) -> ImageFont.FreeTypeFont:
    """Try to load a bundled font, fall back to Pillow default."""
    font_paths = [
        "fonts/JetBrainsMono-Regular.ttf",
        "fonts/RobotoMono-Regular.ttf",
        "fonts/monospace.ttf",
        # Common system paths
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/cour.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ]
    for path in font_paths:
        try:
            return ImageFont.truetype(path, size)
        except (IOError, OSError):
            continue

    # Ultimate fallback: Pillow's built-in bitmap font
    return ImageFont.load_default()


def _load_font_bold(size: int) -> ImageFont.FreeTypeFont:
    """Try to load a bold font variant."""
    font_paths = [
        "fonts/JetBrainsMono-Bold.ttf",
        "fonts/RobotoMono-Bold.ttf",
        "C:/Windows/Fonts/consolab.ttf",
        "C:/Windows/Fonts/courbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ]
    for path in font_paths:
        try:
            return ImageFont.truetype(path, size)
        except (IOError, OSError):
            continue

    return _load_font(size)


# Pre-load font sizes
FONT_TINY   = _load_font(11)
FONT_SMALL  = _load_font(13)
FONT_NORMAL = _load_font(16)
FONT_MEDIUM = _load_font(20)
FONT_LARGE  = _load_font(28)
FONT_HUGE   = _load_font(42)

FONT_SMALL_BOLD  = _load_font_bold(13)
FONT_NORMAL_BOLD = _load_font_bold(16)
FONT_MEDIUM_BOLD = _load_font_bold(20)
FONT_LARGE_BOLD  = _load_font_bold(28)
FONT_HUGE_BOLD   = _load_font_bold(42)


# ── Data Structures ───────────────────────────────────────────

class Position:
    def __init__(self, leg: str, symbol: str, qty: int,
                 entry: float, ltp: float, pnl: float):
        self.leg = leg
        self.symbol = symbol
        self.qty = qty
        self.entry = entry
        self.ltp = ltp
        self.pnl = pnl


class BotState:
    """Holds the full state needed to render the dashboard."""
    def __init__(self):
        self.nifty_ltp: float = 0.0
        self.nifty_change: float = 0.0
        self.nifty_change_pct: float = 0.0
        self.session_pnl: float = 0.0
        self.unrealized_pnl: float = 0.0
        self.supertrend_dir: str = "—"
        self.supertrend_val: float = 0.0
        self.last_update: str = ""
        self.positions: list[Position] = []

        # System status
        self.battery: int = -1
        self.wifi_ok: bool = True
        self.time_str: str = ""
        self.date_str: str = ""

        # Weather (optional)
        self.weather_temp: str = ""
        self.weather_city: str = ""
        self.weather_aqi: str = ""

        # Tasks
        self.tasks: list[tuple[str, bool]] = []  # (text, is_done)


class DashboardRenderer:
    """Renders the 800x600 grayscale dashboard."""

    def __init__(self):
        self.current_page = 0  # 0=overview, 1=markets, 2=helm, 3=tasks
        self.state = BotState()

    def render(self) -> Image.Image:
        """Render the current page and return an 800x600 grayscale Image."""
        img = Image.new("L", (WIDTH, HEIGHT), BG_WHITE)
        draw = ImageDraw.Draw(img)

        # Update time
        now = datetime.now()
        self.state.time_str = now.strftime("%I:%M %p")
        self.state.date_str = now.strftime("%a, %b %d %Y").upper()

        # Header bar
        self._draw_header(draw)

        # Page content
        if self.current_page == 0:
            self._draw_overview(draw)
        elif self.current_page == 1:
            self._draw_markets(draw)
        elif self.current_page == 2:
            self._draw_helm(draw)
        elif self.current_page == 3:
            self._draw_tasks(draw)

        # Bottom nav bar
        self._draw_nav(draw)

        return img

    def render_bytes(self) -> bytes:
        """Render and return raw 8-bit grayscale bytes (480,000 bytes)."""
        img = self.render()
        try:
            # Save PNG for the web dashboard
            img.save("dashboard.png")
        except Exception as e:
            print(f"Failed to save dashboard.png: {e}")
        return img.tobytes()

    # ── Header ────────────────────────────────────────────────

    def _draw_header(self, draw: ImageDraw.Draw):
        # Background line
        draw.rectangle([0, 0, WIDTH, 39], fill=BG_WHITE)
        draw.line([0, 39, WIDTH, 39], fill=FG_BLACK, width=3)

        # Left: date
        draw.text((20, 10), self.state.date_str, fill=FG_BLACK, font=FONT_SMALL_BOLD)

        # Right: status indicators
        net_str = "NET: OK" if self.state.wifi_ok else "NET: --"
        bat_str = f"BAT: {self.state.battery}%" if self.state.battery >= 0 else "BAT: --"
        time_str = self.state.time_str

        right_text = f"{net_str}    {bat_str}    {time_str}"
        bbox = draw.textbbox((0, 0), right_text, font=FONT_SMALL_BOLD)
        tw = bbox[2] - bbox[0]
        draw.text((WIDTH - tw - 20, 10), right_text, fill=FG_BLACK, font=FONT_SMALL_BOLD)

    # ── Navigation Bar ────────────────────────────────────────

    def _draw_nav(self, draw: ImageDraw.Draw):
        nav_y = HEIGHT - 55
        draw.line([0, nav_y, WIDTH, nav_y], fill=FG_BLACK, width=3)

        labels = ["OVERVIEW", "MARKETS", "HELM", "TASKS"]
        btn_w = WIDTH // len(labels)

        for i, label in enumerate(labels):
            x = i * btn_w

            if i == self.current_page:
                # Active: inverted (black bg, white text)
                draw.rectangle([x, nav_y + 2, x + btn_w, HEIGHT], fill=FG_BLACK)
                color = BG_WHITE
            else:
                color = FG_BLACK

            # Vertical separator
            if i > 0:
                draw.line([x, nav_y + 2, x, HEIGHT], fill=FG_BLACK, width=2)

            # Center the label
            bbox = draw.textbbox((0, 0), label, font=FONT_SMALL_BOLD)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = x + (btn_w - tw) // 2
            ty = nav_y + (55 - th) // 2
            draw.text((tx, ty), label, fill=color, font=FONT_SMALL_BOLD)

    # ── Page 0: Overview ──────────────────────────────────────

    def _draw_overview(self, draw: ImageDraw.Draw):
        content_top = 48
        content_bottom = HEIGHT - 60
        divider_x = 490

        # Left column: Primary Index
        draw.text((20, content_top + 5), "PRIMARY INDEX",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 22, divider_x - 30, content_top + 22],
                  fill=FG_BLACK, width=2)

        draw.text((20, content_top + 30), "NIFTY 50 (NSE)",
                  fill=FG_DARK_GRAY, font=FONT_TINY)

        nifty_str = f"{self.state.nifty_ltp:,.2f}"
        draw.text((20, content_top + 45), nifty_str,
                  fill=FG_BLACK, font=FONT_HUGE_BOLD)

        # Change indicator
        if self.state.nifty_change >= 0:
            change_str = f"▲ +{self.state.nifty_change:,.2f} ({self.state.nifty_change_pct:+.2f}%)"
        else:
            change_str = f"▼ {self.state.nifty_change:,.2f} ({self.state.nifty_change_pct:.2f}%)"
        draw.text((20, content_top + 95), change_str,
                  fill=FG_BLACK, font=FONT_NORMAL_BOLD)

        # Commodities section
        commo_y = content_top + 140
        draw.text((20, commo_y), "COMMODITIES OVERVIEW",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, commo_y + 17, divider_x - 30, commo_y + 17],
                  fill=FG_BLACK, width=2)

        # Commodity grid (2x2)
        commodities = [
            ("CRUDE OIL", "6,420", "▼ -24.00"),
            ("GOLD (10g)", "73,150", "▲ +150.00"),
            ("SILVER (1kg)", "91,400", "▲ +300.00"),
            ("USD / INR", "83.45", "▬ 0.00"),
        ]

        grid_x = [20, 240]
        grid_y = [commo_y + 25, commo_y + 115]

        for idx, (name, value, change) in enumerate(commodities):
            col = idx % 2
            row = idx // 2
            bx = grid_x[col]
            by = grid_y[row]

            draw.rectangle([bx, by, bx + 200, by + 80],
                          outline=FG_BLACK, width=1)
            draw.text((bx + 10, by + 8), name,
                      fill=FG_DARK_GRAY, font=FONT_TINY)
            draw.text((bx + 10, by + 25), value,
                      fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
            draw.text((bx + 10, by + 55), change,
                      fill=FG_BLACK, font=FONT_TINY)

        # Vertical divider
        draw.line([divider_x, content_top, divider_x, content_bottom],
                  fill=FG_BLACK, width=2)

        # Right column: HELM summary
        rx = divider_x + 20

        # HELM card (inverted)
        helm_y = content_top + 5
        helm_h = 200
        draw.rectangle([rx, helm_y, WIDTH - 15, helm_y + helm_h], fill=FG_BLACK)

        draw.text((rx + 15, helm_y + 10), "HELM ALGO",
                  fill=BG_WHITE, font=FONT_SMALL_BOLD)
        draw.line([rx + 15, helm_y + 28, WIDTH - 30, helm_y + 28],
                  fill=BG_WHITE, width=1)

        draw.text((rx + 15, helm_y + 35), "SESSION P&L",
                  fill=FG_LIGHT_GRAY, font=FONT_TINY)
        pnl_str = f"+₹{self.state.session_pnl:,.0f}"
        draw.text((rx + 15, helm_y + 50), pnl_str,
                  fill=BG_WHITE, font=FONT_LARGE_BOLD)

        draw.text((rx + 15, helm_y + 90), "UNREALIZED",
                  fill=FG_LIGHT_GRAY, font=FONT_TINY)
        unr_str = f"+₹{self.state.unrealized_pnl:,.0f}"
        draw.text((rx + 15, helm_y + 105), unr_str,
                  fill=BG_WHITE, font=FONT_MEDIUM_BOLD)

        draw.line([rx + 15, helm_y + 145, WIDTH - 30, helm_y + 145],
                  fill=FG_GRAY, width=1)
        draw.text((rx + 15, helm_y + 155), "STATUS",
                  fill=FG_LIGHT_GRAY, font=FONT_TINY)
        draw.text((rx + 130, helm_y + 152), "ACTIVE",
                  fill=BG_WHITE, font=FONT_NORMAL_BOLD)

        # Weather section
        weather_y = helm_y + helm_h + 25
        draw.line([rx, weather_y, WIDTH - 15, weather_y],
                  fill=FG_BLACK, width=1)

        temp_str = self.state.weather_temp or "31°C"
        city_str = self.state.weather_city or "Patiala"
        aqi_str = self.state.weather_aqi or "AQI 42"

        draw.text((rx + 5, weather_y + 10), "☀",
                  fill=FG_BLACK, font=FONT_HUGE)
        draw.text((rx + 55, weather_y + 12), temp_str,
                  fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
        draw.text((rx + 55, weather_y + 38), f"{city_str} • {aqi_str}",
                  fill=FG_DARK_GRAY, font=FONT_TINY)

    # ── Page 1: Markets ───────────────────────────────────────

    def _draw_markets(self, draw: ImageDraw.Draw):
        content_top = 48

        draw.text((20, content_top + 5), "GLOBAL & DOMESTIC MARKETS",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 22, WIDTH - 20, content_top + 22],
                  fill=FG_BLACK, width=2)

        tickers = [
            ("NIFTY 50", "23,767.45", "▲ +112.30"),
            ("BANKNIFTY", "51,450.10", "▼ -45.20"),
            ("SENSEX", "78,210.05", "▲ +320.15"),
            ("CRUDE OIL (MCX)", "6,420.00", "▼ -24.00"),
            ("GOLD (MCX)", "73,150.00", "▲ +150.00"),
            ("USD/INR", "83.45", "▬ 0.00"),
            ("S&P 500 (FUT)", "5,480.25", "▲ +12.50"),
            ("NASDAQ (FUT)", "19,850.75", "▲ +45.00"),
            ("VIX (INDIA)", "13.42", "▼ -0.21"),
        ]

        cols = 3
        card_w = (WIDTH - 60) // cols
        card_h = 110
        gap = 15
        start_y = content_top + 35

        for idx, (symbol, price, change) in enumerate(tickers):
            col = idx % cols
            row = idx // cols
            cx = 20 + col * (card_w + gap)
            cy = start_y + row * (card_h + gap)

            # Card border with thick top
            draw.rectangle([cx, cy, cx + card_w, cy + card_h],
                          outline=FG_BLACK, width=2)
            draw.rectangle([cx, cy, cx + card_w, cy + 6], fill=FG_BLACK)

            draw.text((cx + 15, cy + 15), symbol,
                      fill=FG_BLACK, font=FONT_SMALL_BOLD)
            draw.text((cx + 15, cy + 40), price,
                      fill=FG_BLACK, font=FONT_LARGE_BOLD)
            draw.text((cx + 15, cy + 78), change,
                      fill=FG_BLACK, font=FONT_TINY)

    # ── Page 2: HELM Algo Detail ──────────────────────────────

    def _draw_helm(self, draw: ImageDraw.Draw):
        content_top = 48

        # Title row
        draw.text((20, content_top + 5), "HELM CORE ENGINE",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 22, 300, content_top + 22],
                  fill=FG_BLACK, width=2)
        draw.text((20, content_top + 28), "STRATEGY: DELTA NEUTRAL OPTIONS",
                  fill=FG_DARK_GRAY, font=FONT_TINY)

        # Session PnL (right aligned)
        pnl_str = f"+₹{self.state.session_pnl:,.2f}"
        bbox = draw.textbbox((0, 0), pnl_str, font=FONT_LARGE_BOLD)
        tw = bbox[2] - bbox[0]
        draw.text((WIDTH - 20 - tw, content_top + 5), pnl_str,
                  fill=FG_BLACK, font=FONT_LARGE_BOLD)

        bbox2 = draw.textbbox((0, 0), "TOTAL REALIZED", font=FONT_TINY)
        tw2 = bbox2[2] - bbox2[0]
        draw.text((WIDTH - 20 - tw2, content_top + 38), "TOTAL REALIZED",
                  fill=FG_DARK_GRAY, font=FONT_TINY)

        # Positions table
        table_y = content_top + 60
        table_x = 10
        table_w = WIDTH - 20

        # Table header (inverted)
        header_h = 30
        draw.rectangle([table_x, table_y, table_x + table_w, table_y + header_h],
                       fill=FG_BLACK)

        headers = ["LEG", "INSTRUMENT", "QTY", "ENTRY", "LTP", "U-PnL", "ACTION"]
        col_x = [20, 100, 340, 420, 510, 600, 690]

        for i, h in enumerate(headers):
            draw.text((col_x[i], table_y + 7), h,
                      fill=BG_WHITE, font=FONT_TINY)

        # Table rows
        row_h = 40
        for idx, pos in enumerate(self.state.positions):
            ry = table_y + header_h + idx * row_h

            draw.line([table_x, ry + row_h, table_x + table_w, ry + row_h],
                     fill=FG_BLACK, width=1)

            draw.text((col_x[0], ry + 12), pos.leg.upper(),
                      fill=FG_BLACK, font=FONT_NORMAL)

            # Shorten symbol for display
            sym_short = pos.symbol.replace("NIFTY", "N").replace("28JUL26", "")
            draw.text((col_x[1], ry + 12), sym_short,
                      fill=FG_BLACK, font=FONT_NORMAL)
            draw.text((col_x[2], ry + 12), str(pos.qty),
                      fill=FG_BLACK, font=FONT_NORMAL)
            draw.text((col_x[3], ry + 12), f"{pos.entry:.2f}",
                      fill=FG_BLACK, font=FONT_NORMAL)
            draw.text((col_x[4], ry + 12), f"{pos.ltp:.2f}",
                      fill=FG_BLACK, font=FONT_NORMAL)

            pnl_color = FG_BLACK
            draw.text((col_x[5], ry + 12), f"{pos.pnl:+,.0f}",
                      fill=pnl_color, font=FONT_NORMAL)

            # SQR OFF button
            btn_x = col_x[6]
            btn_y = ry + 8
            draw.rectangle([btn_x, btn_y, btn_x + 70, btn_y + 24],
                          outline=FG_BLACK, width=2)
            draw.text((btn_x + 8, btn_y + 4), "SQR OFF",
                      fill=FG_BLACK, font=FONT_TINY)

        # Table border
        table_bottom = table_y + header_h + len(self.state.positions) * row_h
        draw.rectangle([table_x, table_y, table_x + table_w, table_bottom],
                       outline=FG_BLACK, width=2)

        # Bottom stats
        stat_y = table_bottom + 20
        stats = [
            ("SUPERTREND", f"{self.state.supertrend_dir} ({self.state.supertrend_val:,.0f})"),
            ("LAST TRADE", self.state.last_update[:8] if self.state.last_update else "--"),
            ("DAEMON PING", "12ms"),
        ]

        sx = 20
        for label, value in stats:
            draw.text((sx, stat_y), label, fill=FG_DARK_GRAY, font=FONT_TINY)
            draw.text((sx, stat_y + 15), value, fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
            sx += 250

    # ── Page 3: Tasks ─────────────────────────────────────────

    def _draw_tasks(self, draw: ImageDraw.Draw):
        content_top = 48

        draw.text((20, content_top + 5), "SYSTEM & OPERATIONAL TASKS",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 22, WIDTH - 20, content_top + 22],
                  fill=FG_BLACK, width=2)

        if not self.state.tasks:
            draw.text((20, content_top + 50), "No tasks loaded.",
                      fill=FG_GRAY, font=FONT_NORMAL)
            return

        task_y = content_top + 35
        for text, done in self.state.tasks:
            # Task card
            border_color = FG_GRAY if done else FG_BLACK
            text_color = FG_GRAY if done else FG_BLACK

            draw.rectangle([20, task_y, WIDTH - 20, task_y + 50],
                          outline=border_color, width=2)

            # Checkbox
            cb_x, cb_y = 35, task_y + 12
            draw.rectangle([cb_x, cb_y, cb_x + 26, cb_y + 26],
                          outline=border_color, width=3)
            if done:
                draw.rectangle([cb_x + 2, cb_y + 2, cb_x + 24, cb_y + 24],
                              fill=FG_BLACK)

            # Text
            draw.text((80, task_y + 14), text,
                      fill=text_color, font=FONT_NORMAL)

            task_y += 65


# ── Frame Diffing ─────────────────────────────────────────────

def diff_frames(old_bytes: bytes, new_bytes: bytes,
                width: int = WIDTH, height: int = HEIGHT) -> list[tuple]:
    """
    Compare two raw grayscale frames and return a list of dirty rectangles.

    Returns: list of (x, y, w, h, pixel_bytes) tuples representing
    the minimal set of patches needed to update old → new.

    Algorithm:
      1. Scan row by row for changed pixels.
      2. Group changed rows into vertical spans.
      3. For each span, find the horizontal extent of changes.
      4. Extract the pixel data for that rectangle.
    """
    if len(old_bytes) != width * height or len(new_bytes) != width * height:
        raise ValueError(f"Frame size mismatch: {len(old_bytes)} vs {len(new_bytes)}")

    patches = []

    # Find rows that have changes
    changed_rows = []
    for y in range(height):
        offset = y * width
        row_old = old_bytes[offset:offset + width]
        row_new = new_bytes[offset:offset + width]
        if row_old != row_new:
            changed_rows.append(y)

    if not changed_rows:
        return []

    # Group consecutive changed rows into spans
    spans = []
    span_start = changed_rows[0]
    span_end = changed_rows[0]

    for y in changed_rows[1:]:
        if y == span_end + 1:
            span_end = y
        else:
            spans.append((span_start, span_end))
            span_start = y
            span_end = y
    spans.append((span_start, span_end))

    # For each span, find horizontal extent
    for y_start, y_end in spans:
        min_x = width
        max_x = 0

        for y in range(y_start, y_end + 1):
            offset = y * width
            for x in range(width):
                if old_bytes[offset + x] != new_bytes[offset + x]:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x

        # Extract the patch rectangle
        patch_w = max_x - min_x + 1
        patch_h = y_end - y_start + 1

        patch_pixels = bytearray()
        for y in range(y_start, y_end + 1):
            offset = y * width + min_x
            patch_pixels.extend(new_bytes[offset:offset + patch_w])

        patches.append((min_x, y_start, patch_w, patch_h, bytes(patch_pixels)))

    return patches

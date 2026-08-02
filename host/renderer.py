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
from pilmoji import Pilmoji
import pilmoji.source
pilmoji.source.BaseSource.REQUEST_KWARGS = {'timeout': 3.0}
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
FONT_TINY   = _load_font(14)
FONT_SMALL  = _load_font(17)
FONT_NORMAL = _load_font(21)
FONT_MEDIUM = _load_font(26)
FONT_LARGE  = _load_font(34)
FONT_HUGE   = _load_font(52)

FONT_SMALL_BOLD  = _load_font_bold(17)
FONT_NORMAL_BOLD = _load_font_bold(21)
FONT_MEDIUM_BOLD = _load_font_bold(26)
FONT_LARGE_BOLD  = _load_font_bold(34)
FONT_HUGE_BOLD   = _load_font_bold(52)
FONT_MASSIVE_BOLD = _load_font_bold(72)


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
        self.tasks: list[tuple[str, bool]] = []
        self.settings = {
            'helm_url': 'http://15.207.111.49:6620/Live_Data/bot_state.json',
            'helm_interval': 10.0,
            'helm_show_nifty': True,
            'helm_show_pnl': True,
            'helm_show_positions': True
        }
        self.task_scroll_offset = 0
        self.dark_mode = False
        self.dead_x = []
        self.dead_y = []  # (text, is_done)
        self.preview_x = -1
        self.preview_y = -1

        # Markets Data
        self.markets_data: list[tuple[str, str, str]] = []
        self.tickers_config: list[tuple[str, str]] = [
            ("NIFTY 50", "NIFTY_50:INDEXNSE"),
            ("RELIANCE", "RELIANCE:NSE"),
            ("TCS", "TCS:NSE"),
            ("HDFC BANK", "HDFCBANK:NSE"),
            ("INFY", "INFY:NSE"),
            ("SBIN", "SBIN:NSE"),
            ("CRUDE WTI", "CLW00:NYMEX"),
            ("GOLD", "GCW00:COMEX"),
            ("SILVER", "SIW00:COMEX"),
            ("USD INR", "USD-INR")
        ]
        self.ticker_update_interval = 300 # seconds


class DashboardRenderer:
    """Renders the 800x600 grayscale dashboard."""

    def __init__(self):
        self.current_page = 0  # 0=overview, 1=markets, 2=helm, 3=tasks
        self.state = BotState()

    def render(self) -> Image.Image:
        """Render the complete 800x600 UI into a PIL Image."""
        now = datetime.now()
        self.state.time_str = now.strftime("%I:%M %p")
        self.state.date_str = now.strftime("%a, %b %d %Y").upper()

        img = Image.new("L", (WIDTH, HEIGHT), BG_WHITE)
        draw = ImageDraw.Draw(img)

        # Header bar
        self._draw_header(draw)

        # Page content
        if self.current_page == 0:
            self._draw_overview(draw, img)
        elif self.current_page == 1:
            self._draw_markets(draw)
        elif self.current_page == 2:
            self._draw_helm(draw)
        elif self.current_page == 3:
            self._draw_tasks(draw)
        elif self.current_page == 4:
            self._draw_apps(draw)
        elif self.current_page == 5:
            self._draw_photo(draw)
        elif self.current_page == 6:
            self._draw_calibration(draw)

        # Bottom nav bar (except in fullscreen photo mode)
        if self.current_page != 5:
            self._draw_nav(draw)

        # Draw calibration reference lines if active
        if self.state.preview_x >= 0:
            draw.line([self.state.preview_x, 0, self.state.preview_x, HEIGHT], fill=FG_BLACK, width=2)
        if self.state.preview_y >= 0:
            draw.line([0, self.state.preview_y, WIDTH, self.state.preview_y], fill=FG_BLACK, width=2)

        return img



    def render_bytes(self) -> bytes:
        from PIL import ImageOps
        img = self.render()
        
        # Apply dead pixel correction
        if self.state.dead_x or self.state.dead_y:
            img = self._apply_dead_pixel_correction(img)

        # Force ultra-high contrast (pure black / pure white)
        # Any pixel slightly darker than white becomes pitch black.
        # This removes fuzzy anti-aliasing gray edges and makes e-ink text incredibly sharp.
        img = img.convert("L").point(lambda x: 0 if x < 200 else 255, mode="L")

        if self.state.dark_mode:
            img = ImageOps.invert(img)
            
        return img.tobytes()
        
    def _apply_dead_pixel_correction(self, img):
        current_img = img.copy()
        
        # X shifts
        sorted_x = sorted(self.state.dead_x)
        for dx in reversed(sorted_x):
            if dx >= WIDTH - 1: continue
            right_part = current_img.crop((dx, 0, WIDTH - 1, HEIGHT))
            current_img.paste(right_part, (dx + 1, 0))
            
        # Y shifts
        sorted_y = sorted(self.state.dead_y)
        for dy in reversed(sorted_y):
            if dy >= HEIGHT - 1: continue
            bottom_part = current_img.crop((0, dy, WIDTH, HEIGHT - 1))
            current_img.paste(bottom_part, (0, dy + 1))
            
        return current_img

    def _draw_header(self, draw: ImageDraw.Draw):
        # Background line
        draw.rectangle([0, 0, WIDTH, 39], fill=BG_WHITE)
        draw.line([0, 39, WIDTH, 39], fill=FG_BLACK, width=5)

        # Left: date
        draw.text((20, 10), self.state.date_str, fill=FG_BLACK, font=FONT_SMALL_BOLD)

        # Right: status indicators
        kindle_str = "KINDLE: OK" if getattr(self.state, 'kindle_connected', False) else "KINDLE: OFF"
        net_str = "NET: OK" if self.state.wifi_ok else "NET: --"
        bat_str = f"BAT: {self.state.battery}%" if self.state.battery >= 0 else "BAT: --"
        time_str = self.state.time_str

        right_text = f"{kindle_str}    {net_str}    {bat_str}    {time_str}"
        bbox = draw.textbbox((0, 0), right_text, font=FONT_SMALL_BOLD)
        tw = bbox[2] - bbox[0]
        draw.text((WIDTH - tw - 20, 10), right_text, fill=FG_BLACK, font=FONT_SMALL_BOLD)

    # ── Navigation Bar ────────────────────────────────────────

    def _draw_nav(self, draw: ImageDraw.Draw):
        nav_y = HEIGHT - 55
        draw.line([0, nav_y, WIDTH, nav_y], fill=FG_BLACK, width=5)

        labels = ["OVERVIEW", "MARKETS", "HELM", "TASKS"]
        plus_w = 55
        btn_w = (WIDTH - plus_w) // len(labels)

        for i, label in enumerate(labels):
            x = i * btn_w

            if i == self.current_page:
                draw.rounded_rectangle([x + 3, nav_y + 5, x + btn_w - 3, HEIGHT - 5], radius=8, outline=FG_BLACK, width=4)
                color = FG_BLACK
            else:
                color = FG_BLACK

            if i > 0:
                draw.line([x, nav_y + 2, x, HEIGHT], fill=FG_BLACK, width=4)

            bbox = draw.textbbox((0, 0), label, font=FONT_SMALL_BOLD)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = x + (btn_w - tw) // 2
            ty = nav_y + (55 - th) // 2
            draw.text((tx, ty), label, fill=color, font=FONT_SMALL_BOLD)

        # Draw the + button
        plus_x = len(labels) * btn_w
        draw.line([plus_x, nav_y + 2, plus_x, HEIGHT], fill=FG_BLACK, width=4)
        
        if self.current_page == 4:
            draw.rounded_rectangle([plus_x + 3, nav_y + 5, WIDTH - 3, HEIGHT - 5], radius=8, outline=FG_BLACK, width=4)
            color = FG_BLACK
        else:
            color = FG_BLACK
            
        label = "+"
        bbox = draw.textbbox((0, 0), label, font=FONT_LARGE_BOLD)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = plus_x + (plus_w - tw) // 2
        ty = nav_y + (55 - th) // 2 - 4
        draw.text((tx, ty), label, fill=color, font=FONT_LARGE_BOLD)

    # ── Page 0: Overview ───────────────────────────────────────

    def _draw_weather_icon(self, draw: ImageDraw.Draw, x: int, y: int, icon: str):
        # Base shapes
        def draw_sun(cx, cy):
            draw.ellipse([cx-10, cy-10, cx+10, cy+10], outline=FG_BLACK, width=3)
            rays = [(0, -14), (0, 14), (-14, 0), (14, 0), (-10, -10), (10, 10), (-10, 10), (10, -10)]
            for dx, dy in rays:
                draw.line([cx + dx*0.9, cy + dy*0.9, cx + dx*1.3, cy + dy*1.3], fill=FG_BLACK, width=2)
                
        def draw_moon(cx, cy):
            draw.ellipse([cx-10, cy-10, cx+10, cy+10], fill=FG_BLACK)
            draw.ellipse([cx-4, cy-14, cx+16, cy+6], fill=BG_WHITE)

        def draw_cloud(cx, cy):
            draw.ellipse([cx-10, cy-10, cx+10, cy+10], fill=BG_WHITE, outline=FG_BLACK, width=3)
            draw.ellipse([cx-20, cy-3, cx-5, cy+12], fill=BG_WHITE, outline=FG_BLACK, width=3)
            draw.ellipse([cx, cy-1, cx+15, cy+12], fill=BG_WHITE, outline=FG_BLACK, width=3)
            draw.rectangle([cx-10, cy+2, cx+5, cy+11], fill=BG_WHITE)

        def draw_rain(cx, cy):
            for dx in [-10, 0, 10]:
                draw.line([cx+dx, cy+14, cx+dx-3, cy+20], fill=FG_BLACK, width=2)

        cx, cy = x + 18, y + 15
        
        if icon == "sun":
            draw_sun(cx, cy)
        elif icon == "moon":
            draw_moon(cx, cy)
        elif icon == "partly_cloudy_day":
            draw_sun(cx-5, cy-5)
            draw_cloud(cx+5, cy+5)
        elif icon == "partly_cloudy_night":
            draw_moon(cx-5, cy-5)
            draw_cloud(cx+5, cy+5)
        elif icon == "cloud":
            draw_cloud(cx, cy)
        elif icon == "rain":
            draw_cloud(cx, cy-5)
            draw_rain(cx, cy-5)
        elif icon == "rain_night":
            draw_moon(cx-10, cy-10)
            draw_cloud(cx, cy-5)
            draw_rain(cx, cy-5)
        elif icon == "snow":
            draw_cloud(cx, cy-5)
            for dx in [-8, 2, 12]:
                sy = cy + 15
                sx = cx + dx
                draw.line([sx-2, sy, sx+2, sy], fill=FG_BLACK, width=1)
                draw.line([sx, sy-2, sx, sy+2], fill=FG_BLACK, width=1)
        elif icon == "storm":
            draw_cloud(cx, cy-5)
            draw.polygon([(cx, cy+10), (cx-5, cy+17), (cx+2, cy+17), (cx-2, cy+25), (cx+6, cy+13), (cx-1, cy+13)], fill=FG_BLACK)
        else:
            draw_sun(cx, cy)

    def _draw_overview(self, draw: ImageDraw.Draw, img=None):
        content_top = 48
        content_bottom = HEIGHT - 60
        divider_x = 490

        # Left column: Primary Index
        draw.text((20, content_top + 5), "PRIMARY INDEX",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 28, divider_x - 30, content_top + 28],
                  fill=FG_BLACK, width=4)

        draw.text((20, content_top + 35), "NIFTY 50 (NSE)",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)

        nifty_str = f"{self.state.nifty_ltp:,.2f}"
        draw.text((20, content_top + 50), nifty_str,
                  fill=FG_BLACK, font=FONT_MASSIVE_BOLD)

        # Change indicator
        if self.state.nifty_change >= 0:
            change_str = f"▲ +{self.state.nifty_change:,.2f}    ({self.state.nifty_change_pct:+.2f}%)"
        else:
            change_str = f"▼ {self.state.nifty_change:,.2f}    ({self.state.nifty_change_pct:.2f}%)"
        draw.text((20, content_top + 130), change_str,
                  fill=FG_BLACK, font=FONT_NORMAL_BOLD)

        # Commodities section
        commo_y = content_top + 175
        draw.text((20, commo_y), "COMMODITIES OVERVIEW",
                  fill=FG_BLACK, font=FONT_NORMAL_BOLD)
        draw.line([20, commo_y + 25, divider_x - 30, commo_y + 25],
                  fill=FG_BLACK, width=4)

        # Commodity grid (2x2) - Dynamic from state
        prices = {n: p for (n, p, _) in self.state.markets_data}
        commodities = [
            ("CRUDE WTI ($/bbl)", f"${prices.get('CRUDE WTI', '75.00')}", "—"),
            ("GOLD ($/oz)", f"${prices.get('GOLD', '2400.00')}", "—"),
            ("SILVER ($/oz)", f"${prices.get('SILVER', '29.00')}", "—"),
        ]

        grid_x = [20, 240]
        grid_y = [commo_y + 35, commo_y + 125]

        for idx, (name, value, change) in enumerate(commodities):
            col = idx % 2
            row = idx // 2
            bx = grid_x[col]
            by = grid_y[row]

            draw.rounded_rectangle([bx, by, bx + 200, by + 80],
                          radius=10, outline=FG_BLACK, width=4)
            if img:
                with Pilmoji(img) as pilmoji:
                    pilmoji.text((bx + 10, by + 8), name, fill=FG_BLACK, font=FONT_SMALL_BOLD)
            else:
                draw.text((bx + 10, by + 8), name, fill=FG_BLACK, font=FONT_SMALL_BOLD)
            draw.text((bx + 10, by + 25), value,
                      fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
            draw.text((bx + 10, by + 55), change,
                      fill=FG_BLACK, font=FONT_TINY)

        # Divider for aftermarket/currency section
        gn_y = grid_y[1] + 100
        draw.line([20, gn_y - 15, divider_x - 30, gn_y - 15], fill=FG_GRAY, width=2)
        
        # GIFT Nifty logic
        from datetime import timedelta
        ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
        is_after_market = ist_now.hour >= 16 or ist_now.hour < 9 or (ist_now.hour == 15 and ist_now.minute >= 45)
        if is_after_market and hasattr(self.state, "gift_nifty_price"):
            draw.rounded_rectangle([20, gn_y, 220, gn_y + 80], radius=10, outline=FG_BLACK, width=4)
            draw.text((30, gn_y + 8), "GIFT NIFTY", fill=FG_BLACK, font=FONT_SMALL_BOLD)
            draw.text((30, gn_y + 25), str(self.state.gift_nifty_price), fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
            change_str = getattr(self.state, "gift_nifty_change", "")
            draw.text((30, gn_y + 55), change_str, fill=FG_BLACK, font=FONT_TINY)
            
        # USD INR logic (Parallel to GIFT Nifty, at X=240)
        draw.rounded_rectangle([240, gn_y, 440, gn_y + 80], radius=10, outline=FG_BLACK, width=4)
        draw.text((250, gn_y + 8), "USD INR", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((250, gn_y + 25), f"₹{prices.get('USD INR', '83.45')}", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)

        # Vertical divider
        draw.line([divider_x, content_top, divider_x, content_bottom],
                  fill=FG_BLACK, width=4)

        # Right column: HELM summary
        rx = divider_x + 20

        # HELM card (inverted)
        helm_y = content_top + 5
        helm_h = 200
        draw.rounded_rectangle([rx, helm_y, WIDTH - 15, helm_y + helm_h], radius=15, fill=FG_BLACK)

        draw.text((rx + 15, helm_y + 10), "HELM",
                  fill=BG_WHITE, font=FONT_MEDIUM_BOLD)
        draw.line([rx + 15, helm_y + 40, WIDTH - 30, helm_y + 40],
                  fill=BG_WHITE, width=3)

        draw.text((rx + 15, helm_y + 50), "SESSION P&L",
                  fill=BG_WHITE, font=FONT_SMALL_BOLD)
        pnl_str = f"+₹{self.state.session_pnl:,.0f}" if self.state.session_pnl >= 0 else f"-₹{abs(self.state.session_pnl):,.0f}"
        draw.text((rx + 15, helm_y + 70), pnl_str,
                  fill=BG_WHITE, font=FONT_LARGE_BOLD)

        draw.text((rx + 15, helm_y + 115), "UNREALIZED",
                  fill=BG_WHITE, font=FONT_SMALL_BOLD)
        unr_str = f"+₹{self.state.unrealized_pnl:,.0f}" if self.state.unrealized_pnl >= 0 else f"-₹{abs(self.state.unrealized_pnl):,.0f}"
        draw.text((rx + 15, helm_y + 135), unr_str,
                  fill=BG_WHITE, font=FONT_MEDIUM_BOLD)

        # Weather section
        weather_y = helm_y + helm_h + 15
        draw.line([rx, weather_y, WIDTH - 15, weather_y],
                  fill=FG_BLACK, width=3)

        temp_str = self.state.weather_temp or "31°C"
        city_str = self.state.weather_city or "Patiala"
        aqi_str = self.state.weather_aqi or "AQI 42"
        icon_name = getattr(self.state, "weather_icon", "sun")

        self._draw_weather_icon(draw, rx + 10, weather_y + 10, icon_name)
        draw.text((rx + 65, weather_y + 12), temp_str,
                  fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
        draw.text((rx + 65, weather_y + 38), f"{city_str} | {aqi_str}",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)

        # Task Stats section
        tasks_y = weather_y + 70
        total_tasks = len(self.state.tasks)
        completed = sum(1 for _, done in self.state.tasks if done)
        pending = total_tasks - completed
        
        box_y = tasks_y
        draw.rounded_rectangle([rx, box_y, WIDTH - 15, box_y + 110], radius=10, outline=FG_BLACK, width=4)
        
        draw.text((rx + 15, box_y + 12), "TASK SUMMARY",
                  fill=FG_BLACK, font=FONT_NORMAL_BOLD)
        draw.line([rx + 15, box_y + 40, WIDTH - 30, box_y + 40], fill=FG_BLACK, width=2)
        
        draw.text((rx + 15, box_y + 50), "COMPLETED:", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((rx + 140, box_y + 45), f"{completed}", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
        
        draw.text((rx + 15, box_y + 75), "PENDING:", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((rx + 140, box_y + 70), f"{pending}", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)

    # ── Page 1: Markets ───────────────────────────────────────

    def _draw_markets(self, draw: ImageDraw.Draw):
        content_top = 48

        draw.text((20, content_top + 5), "GLOBAL & DOMESTIC MARKETS",
                  fill=FG_BLACK, font=FONT_NORMAL_BOLD)
        draw.line([20, content_top + 30, WIDTH - 20, content_top + 30],
                  fill=FG_BLACK, width=4)

        if self.state.markets_data:
            tickers = self.state.markets_data
        else:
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
        
        # Display max 9 tickers
        tickers = tickers[:9]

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
                          outline=FG_BLACK, width=4)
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
        draw.text((20, content_top + 5), "HELM ENGINE",
                  fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
        draw.line([20, content_top + 35, 300, content_top + 35],
                  fill=FG_BLACK, width=4)
                  
        if self.state.settings.get('helm_show_nifty', True):
            draw.text((20, content_top + 45), f"STRATEGY: DELTA NEUTRAL | NIFTY: {self.state.nifty_ltp:,.2f}",
                      fill=FG_BLACK, font=FONT_SMALL_BOLD)
        else:
            draw.text((20, content_top + 45), "STRATEGY: DELTA NEUTRAL OPTIONS",
                      fill=FG_BLACK, font=FONT_SMALL_BOLD)

        # Session PnL (right aligned)
        if self.state.settings.get('helm_show_pnl', True):
            pnl_str = f"{'+' if self.state.session_pnl >= 0 else ''}₹{self.state.session_pnl:,.2f}"
            bbox = draw.textbbox((0, 0), pnl_str, font=FONT_LARGE_BOLD)
            tw = bbox[2] - bbox[0]
            draw.text((WIDTH - 20 - tw, content_top + 5), pnl_str,
                      fill=FG_BLACK, font=FONT_LARGE_BOLD)

            bbox2 = draw.textbbox((0, 0), "TOTAL REALIZED", font=FONT_TINY)
            tw2 = bbox2[2] - bbox2[0]
            draw.text((WIDTH - 20 - tw2, content_top + 38), "TOTAL REALIZED",
                      fill=FG_BLACK, font=FONT_SMALL_BOLD)

        # Positions table
        if not self.state.settings.get('helm_show_positions', True):
            return

        table_y = content_top + 75
        table_x = 10
        table_w = WIDTH - 20

        # Table header (inverted)
        header_h = 30
        draw.rectangle([table_x, table_y, table_x + table_w, table_y + header_h],
                       fill=FG_BLACK)

        headers = ["LEG", "QTY", "ENTRY", "INSTRUMENT", "LTP", "U-PnL"]
        col_x = [15, 90, 245, 345, 530, 640]

        for i, h in enumerate(headers):
            draw.text((col_x[i], table_y + 7), h,
                      fill=BG_WHITE, font=FONT_SMALL_BOLD)

        # Table rows
        row_h = 40
        import re
        for idx, pos in enumerate(self.state.positions):
            ry = table_y + header_h + idx * row_h

            draw.line([table_x, ry + row_h, table_x + table_w, ry + row_h],
                     fill=FG_BLACK, width=3)

            draw.text((col_x[0], ry + 12), pos.leg.upper(),
                      fill=FG_BLACK, font=FONT_NORMAL_BOLD)

            # Shorten symbol for display using regex
            sym_short = pos.symbol
            m = re.match(r"(NIFTY|BANKNIFTY|FINNIFTY|MIDCPNIFTY|SENSEX)(\d{2}[A-Z]{3}\d{2})(\d+)(CE|PE)", sym_short)
            if m:
                idx_name = m.group(1)
                if idx_name == "BANKNIFTY": pfx = "BN"
                elif idx_name == "FINNIFTY": pfx = "FN"
                elif idx_name == "MIDCPNIFTY": pfx = "MN"
                elif idx_name == "SENSEX": pfx = "SX"
                else: pfx = "NF"
                sym_short = f"{pfx} {m.group(3)} {m.group(4)}"
            else:
                sym_short = sym_short.replace("NIFTY", "N").replace("28JUL26", "")[:12]
            
            draw.text((col_x[1], ry + 12), str(pos.qty),
                      fill=FG_BLACK, font=FONT_NORMAL_BOLD)
            draw.text((col_x[2], ry + 12), f"{pos.entry:.2f}",
                      fill=FG_BLACK, font=FONT_NORMAL_BOLD)
            draw.text((col_x[3], ry + 12), sym_short,
                      fill=FG_BLACK, font=FONT_NORMAL_BOLD)
            draw.text((col_x[4], ry + 12), f"{pos.ltp:.2f}",
                      fill=FG_BLACK, font=FONT_NORMAL_BOLD)

            pnl_color = FG_BLACK
            draw.text((col_x[5], ry + 12), f"{pos.pnl:+,.0f}",
                      fill=pnl_color, font=FONT_NORMAL)

        # Table border
        table_bottom = table_y + header_h + len(self.state.positions) * row_h
        draw.rectangle([table_x, table_y, table_x + table_w, table_bottom],
                       outline=FG_BLACK, width=4)

        # Bottom stats
        stat_y = table_bottom + 20
        
        draw.text((20, stat_y), "SUPERTREND", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((20, stat_y + 15), f"{self.state.supertrend_dir} ({self.state.supertrend_val:,.0f})", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)

        draw.text((20, stat_y + 55), "LAST TRADE", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((20, stat_y + 70), str(self.state.last_update) if self.state.last_update else "--", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)

        draw.text((400, stat_y), "DAEMON PING", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((400, stat_y + 15), getattr(self.state, "daemon_ping", "12ms"), fill=FG_BLACK, font=FONT_MEDIUM_BOLD)

    # ── Page 3: Tasks ─────────────────────────────────────────



    def _draw_tasks(self, draw: ImageDraw.Draw):
        import textwrap
        content_top = 48

        draw.text((20, content_top + 5), "TASKS",
                  fill=FG_BLACK, font=FONT_NORMAL_BOLD)
        draw.line([20, content_top + 30, WIDTH - 20, content_top + 30],
                  fill=FG_BLACK, width=4)

        if not self.state.tasks:
            draw.text((20, content_top + 50), "No tasks loaded.",
                      fill=FG_BLACK, font=FONT_NORMAL)
            return

        # Up button
        if self.state.task_scroll_offset > 0:
            up_btn = [680, content_top + 30, 740, content_top + 90]
            draw.rectangle(up_btn, fill=BG_WHITE, outline=FG_BLACK, width=4)
            draw.polygon([(710, content_top + 45), (695, content_top + 70), (725, content_top + 70)], fill=FG_BLACK)

        task_y = content_top + 50
        visible_tasks = self.state.tasks[self.state.task_scroll_offset:]
        

        for idx_offset, (text, done) in enumerate(visible_tasks):
            border_color = FG_BLACK
            text_color = FG_BLACK

            lines = textwrap.wrap(text, width=37)
            line_height = 40
            box_height = max(70, len(lines) * line_height + 20)

            if task_y + box_height > HEIGHT - 75:
                # Down button
                if idx_offset > 0:
                    down_btn = [680, HEIGHT - 150, 740, HEIGHT - 90]
                    draw.rectangle(down_btn, fill=BG_WHITE, outline=FG_BLACK, width=4)
                    draw.polygon([(695, HEIGHT - 135), (725, HEIGHT - 135), (710, HEIGHT - 110)], fill=FG_BLACK)
                break

            # Draw task first! (Pillow handles clipping automatically if it goes off-screen)
            draw.rectangle([20, task_y, 760, task_y + box_height],
                          outline=border_color, width=4)

            # Checkbox vertically centered
            cb_x = 35
            cb_y = task_y + (box_height // 2) - 13
            draw.rectangle([cb_x, cb_y, cb_x + 26, cb_y + 26],
                          outline=border_color, width=5)
            if done:
                draw.rectangle([cb_x + 4, cb_y + 4, cb_x + 22, cb_y + 22],
                              fill=FG_BLACK)

            # Text
            text_y = task_y + (box_height - (len(lines) * line_height)) // 2
            for line in lines:
                draw.text((80, text_y), line, fill=text_color, font=FONT_MEDIUM_BOLD)
                if done:
                    draw.line([80, text_y + 20, 80 + FONT_MEDIUM_BOLD.getlength(line), text_y + 20], fill=FG_BLACK, width=4)
                text_y += line_height

            task_y += box_height + 15

    def _draw_apps(self, draw: ImageDraw.Draw):
        self._draw_header(draw)
        content_top = 48
        draw.text((20, content_top + 5), "APPS & EXTRAS", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 28, 150, content_top + 28], fill=FG_BLACK, width=4)
        
        # Photo Frame App button
        draw.rounded_rectangle([40, 100, 200, 220], radius=12, outline=FG_BLACK, width=5)
        
        draw.rectangle([80, 130, 160, 180], outline=FG_BLACK, width=4)
        draw.polygon([(80, 180), (100, 150), (130, 180)], fill=FG_BLACK)
        draw.polygon([(110, 180), (140, 140), (160, 180)], fill=FG_BLACK)
        draw.ellipse([135, 135, 145, 145], fill=FG_BLACK)
        draw.text((82, 190), "Photo Frame", font=FONT_SMALL_BOLD, fill=FG_BLACK)
        
        # Dark Mode Toggle App button
        draw.rounded_rectangle([240, 100, 400, 220], radius=12, outline=FG_BLACK, width=5)
        dm_text = "Dark Mode: ON" if getattr(self.state, 'dark_mode', False) else "Dark Mode: OFF"
        draw.text((250, 190), dm_text, font=FONT_SMALL_BOLD, fill=FG_BLACK)
        
        # Just drawing a simple moon/sun icon
        draw.ellipse([290, 130, 350, 190], outline=FG_BLACK, width=4)



        # Dark Mode Toggle Button
        dm_color = FG_BLACK if self.state.dark_mode else BG_WHITE
        dm_text_color = BG_WHITE if self.state.dark_mode else FG_BLACK
        draw.rounded_rectangle([240, 100, 400, 220], radius=12, fill=dm_color, outline=FG_BLACK, width=5)
        draw.text((270, 150), "DARK MODE", font=FONT_SMALL_BOLD, fill=dm_text_color)
        status = "ON" if self.state.dark_mode else "OFF"
        draw.text((305, 180), status, font=FONT_MEDIUM_BOLD, fill=dm_text_color)

        # Screen Calibration Button
        draw.rounded_rectangle([440, 100, 600, 220], radius=12, outline=FG_BLACK, width=5)
        draw.line([460, 150, 580, 150], fill=FG_BLACK, width=2)
        draw.line([480, 140, 480, 160], fill=FG_BLACK, width=2)
        draw.line([520, 140, 520, 160], fill=FG_BLACK, width=2)
        draw.line([560, 140, 560, 160], fill=FG_BLACK, width=2)
        draw.text((455, 180), "Calibration", font=FONT_SMALL_BOLD, fill=FG_BLACK)


    def _draw_photo(self, draw: ImageDraw.Draw):
        import os
        if os.path.exists("photo.png"):
            try:
                photo = Image.open("photo.png").convert("L")
                photo = photo.resize((WIDTH, HEIGHT))
                draw._image.paste(photo, (0, 0))
                
                # Small exit button in top left
                draw.rectangle([0, 0, 80, 40], fill=BG_WHITE, outline=FG_BLACK, width=4)
                draw.text((15, 8), "EXIT", fill=FG_BLACK, font=FONT_SMALL_BOLD)
                return
            except Exception as e:
                print(f"Failed to load photo.png: {e}")
                
        # Fallback if no photo
        draw.rectangle([0, 0, WIDTH, HEIGHT], fill=BG_WHITE)
        draw.text((WIDTH//2 - 100, HEIGHT//2), "No Photo Uploaded", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
        draw.rectangle([0, 0, 80, 40], fill=BG_WHITE, outline=FG_BLACK, width=4)
        draw.text((15, 8), "EXIT", fill=FG_BLACK, font=FONT_SMALL_BOLD)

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
    min_y = height
    max_y = -1
    for y in range(height):
        offset = y * width
        if old_bytes[offset:offset + width] != new_bytes[offset:offset + width]:
            if y < min_y:
                min_y = y
            if y > max_y:
                max_y = y

    if max_y == -1:
        return []

    # Find horizontal extent within the vertical bounding box
    min_x = width
    max_x = -1
    for y in range(min_y, max_y + 1):
        offset = y * width
        for x in range(width):
            if old_bytes[offset + x] != new_bytes[offset + x]:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x

    # Extract the single patch rectangle
    patch_w = max_x - min_x + 1
    patch_h = max_y - min_y + 1

    patch_pixels = bytearray()
    for y in range(min_y, max_y + 1):
        offset = y * width + min_x
        patch_pixels.extend(new_bytes[offset:offset + patch_w])

    return [(min_x, min_y, patch_w, patch_h, bytes(patch_pixels))]

    # ── Page 6: Calibration ───────────────────────────────────
    
    def _draw_calibration(self, draw: ImageDraw.Draw):
        draw.rectangle([0, 0, WIDTH, HEIGHT], fill=BG_WHITE)
        
        # Grid
        for x in range(0, WIDTH, 50):
            draw.line([x, 0, x, HEIGHT], fill=FG_LIGHT_GRAY, width=1)
            draw.text((x + 2, 20), str(x), fill=FG_BLACK, font=FONT_TINY)
            draw.text((x + 2, HEIGHT - 30), str(x), fill=FG_BLACK, font=FONT_TINY)
            
        for y in range(0, HEIGHT, 50):
            draw.line([0, y, WIDTH, y], fill=FG_LIGHT_GRAY, width=1)
            draw.text((20, y + 2), str(y), fill=FG_BLACK, font=FONT_TINY)
            draw.text((WIDTH - 40, y + 2), str(y), fill=FG_BLACK, font=FONT_TINY)
            
        for x in range(0, WIDTH, 10):
            draw.line([x, 0, x, 10], fill=FG_BLACK, width=1)
            
        for y in range(0, HEIGHT, 10):
            draw.line([0, y, 10, y], fill=FG_BLACK, width=1)

        draw.rectangle([WIDTH//2 - 150, HEIGHT//2 - 60, WIDTH//2 + 150, HEIGHT//2 + 60], fill=BG_WHITE, outline=FG_BLACK, width=4)
        draw.text((WIDTH//2 - 130, HEIGHT//2 - 40), "CALIBRATION MODE", fill=FG_BLACK, font=FONT_MEDIUM_BOLD)
        draw.text((WIDTH//2 - 130, HEIGHT//2), "Use the Web UI to add", fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.text((WIDTH//2 - 130, HEIGHT//2 + 20), "dead X/Y coordinates.", fill=FG_BLACK, font=FONT_SMALL_BOLD)

        # Exit button
        draw.rectangle([0, 0, 80, 40], fill=BG_WHITE, outline=FG_BLACK, width=4)
        draw.text((15, 8), "EXIT", fill=FG_BLACK, font=FONT_SMALL_BOLD)

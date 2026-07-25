"""
preview.py — Desktop Preview / Simulator for KindleFB-Stream

Renders the dashboard locally using Pillow and displays it in a window
so you can see exactly what the Kindle would display without needing
the physical device connected.

Usage:
    python preview.py                    # Static preview
    python preview.py --live             # Auto-refreshes every 5s
    python preview.py --save output.png  # Save to file

Requires: Pillow (pip install Pillow)
"""

import argparse
import sys
import time

from renderer import DashboardRenderer, BotState, Position, WIDTH, HEIGHT


def load_demo_data(state: BotState):
    """Identical to server.py demo data."""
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
    state.weather_temp = "31\u00b0C"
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


def main():
    parser = argparse.ArgumentParser(description="KindleFB-Stream Desktop Preview")
    parser.add_argument("--page", type=int, default=0, choices=[0, 1, 2, 3],
                        help="Page to render (0=overview, 1=markets, 2=helm, 3=tasks)")
    parser.add_argument("--save", type=str, default=None,
                        help="Save rendered frame to file instead of displaying")
    parser.add_argument("--all", action="store_true",
                        help="Render all pages and save as separate files")
    parser.add_argument("--live", action="store_true",
                        help="Live preview with auto-refresh")
    args = parser.parse_args()

    renderer = DashboardRenderer()
    load_demo_data(renderer.state)

    if args.all:
        page_names = ["overview", "markets", "helm", "tasks"]
        for i, name in enumerate(page_names):
            renderer.current_page = i
            img = renderer.render()
            filename = f"preview_{name}.png"
            img.save(filename)
            print(f"Saved: {filename}")
        return

    renderer.current_page = args.page

    if args.save:
        img = renderer.render()
        img.save(args.save)
        print(f"Saved: {args.save} ({WIDTH}x{HEIGHT} grayscale)")
        return

    # Display in window
    img = renderer.render()

    if args.live:
        print("Live preview mode. Press Ctrl+C to exit.")
        print("Refreshing every 5 seconds...")
        try:
            while True:
                img = renderer.render()
                img.show()
                time.sleep(5)
        except KeyboardInterrupt:
            print("\nDone.")
    else:
        print(f"Showing page {args.page} ({WIDTH}x{HEIGHT})")
        print("Close the image window to exit.")
        img.show()


if __name__ == "__main__":
    main()

import re

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'r', encoding='utf-8') as f:
    s_text = f.read()

tickers_helpers = '''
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

'''

if "def save_tickers():" not in s_text:
    s_text = s_text.replace("def save_tasks():", tickers_helpers + "def save_tasks():")

# Update add_ticker and delete_ticker to save
s_text = s_text.replace("GLOBAL_RENDERER.state.tickers_config.append((name, symbol))\n                    GLOBAL_RENDERER.state.force_scraper_wake = True", "GLOBAL_RENDERER.state.tickers_config.append((name, symbol))\n                    save_tickers()\n                    GLOBAL_RENDERER.state.force_scraper_wake = True")

s_text = s_text.replace("removed = GLOBAL_RENDERER.state.tickers_config.pop(idx)\n                    GLOBAL_RENDERER.state.force_scraper_wake = True", "removed = GLOBAL_RENDERER.state.tickers_config.pop(idx)\n                    save_tickers()\n                    GLOBAL_RENDERER.state.force_scraper_wake = True")

if "load_tickers()" not in s_text:
    s_text = s_text.replace("load_tasks()", "load_tasks()\n    load_tickers()")

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'w', encoding='utf-8') as f:
    f.write(s_text)

print("Tickers persistence update applied to server.py")

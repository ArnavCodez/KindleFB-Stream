import re

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Primary Index spacing and bold
text = text.replace('draw.line([20, content_top + 22, divider_x - 30, content_top + 22],', 'draw.line([20, content_top + 28, divider_x - 30, content_top + 28],')
text = text.replace('draw.text((20, content_top + 30), "NIFTY 50 (NSE)",\n                  fill=FG_DARK_GRAY, font=FONT_TINY)', 'draw.text((20, content_top + 35), "NIFTY 50 (NSE)",\n                  fill=FG_BLACK, font=FONT_SMALL_BOLD)')

# Price size: FONT_HUGE_BOLD -> replace with FONT_MASSIVE_BOLD
text = text.replace('font=FONT_HUGE_BOLD)', 'font=FONT_MASSIVE_BOLD)')
# Create FONT_MASSIVE_BOLD in renderer.py
text = text.replace('FONT_HUGE_BOLD = ImageFont.truetype(FONT_BOLD, 120)', 'FONT_HUGE_BOLD = ImageFont.truetype(FONT_BOLD, 120)\nFONT_MASSIVE_BOLD = ImageFont.truetype(FONT_BOLD, 140)')

# Fix % change string to add spaces
text = text.replace('f"▲ +{self.state.nifty_change:,.2f} ({self.state.nifty_change_pct:+.2f}%)"', 'f"▲ +{self.state.nifty_change:,.2f}    ({self.state.nifty_change_pct:+.2f}%)"')
text = text.replace('f"▼ {self.state.nifty_change:,.2f} ({self.state.nifty_change_pct:.2f}%)"', 'f"▼ {self.state.nifty_change:,.2f}    ({self.state.nifty_change_pct:.2f}%)"')

# 2. Bottom Nav Outline instead of fill
nav_code_old = '''
            if i == self.current_page:
                draw.rectangle([x, nav_y, x + btn_w, HEIGHT], fill=FG_BLACK)
                draw.text((x + tx, nav_y + ty), label, fill=BG_WHITE, font=FONT_SMALL_BOLD)
            else:
                draw.text((x + tx, nav_y + ty), label, fill=FG_BLACK, font=FONT_SMALL_BOLD)
'''
nav_code_new = '''
            if i == self.current_page:
                draw.rectangle([x + 10, nav_y + 10, x + btn_w - 10, HEIGHT - 10], outline=FG_BLACK, width=4)
                draw.text((x + tx, nav_y + ty), label, fill=FG_BLACK, font=FONT_SMALL_BOLD)
            else:
                draw.text((x + tx, nav_y + ty), label, fill=FG_BLACK, font=FONT_SMALL_BOLD)
'''
text = text.replace(nav_code_old.strip(), nav_code_new.strip())

# 3. Markets list text bolder
text = text.replace('fill=FG_DARK_GRAY, font=FONT_TINY)', 'fill=FG_BLACK, font=FONT_SMALL_BOLD)')
text = text.replace('fill=FG_BLACK, font=FONT_NORMAL)', 'fill=FG_BLACK, font=FONT_NORMAL_BOLD)')
# For the right side (commodities), we also make values bolder.
# And replace the static commodities list with dynamic ones using emojis.
commo_old = '''
        # Commodity grid (2x2)
        commodities = [
            ("CRUDE OIL", "6,420", "▼ -24.00"),
            ("GOLD (10g)", "73,150", "▲ +150.00"),
            ("SILVER (1kg)", "91,400", "▲ +300.00"),
            ("USD / INR", "83.45", "▬ 0.00"),
        ]
'''

commo_new = '''
        # Commodity grid (2x2) - Dynamic from state
        prices = {n: p for (n, p, _) in self.state.markets_data}
        commodities = [
            ("[🛢] CRUDE WTI", prices.get("CLW00:NYMEX", "6,420"), "▬"),
            ("[🪙] GOLD", prices.get("GCW00:COMEX", "73,150"), "▬"),
            ("[✨] SILVER", prices.get("SIW00:COMEX", "91,400"), "▬"),
            ("[💵] USD INR", prices.get("USD-INR", "83.45"), "▬"),
        ]
'''
text = text.replace(commo_old.strip(), commo_new.strip())

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated renderer.py successfully")

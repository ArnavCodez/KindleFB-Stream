import re

# 1. Update renderer.py (tasks fix)
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    r_text = f.read()

# I will replace the task drawing loop in _draw_tasks to draw BEFORE checking bounds
tasks_loop = '''
        for idx_offset, (text, done) in enumerate(visible_tasks):
            border_color = FG_GRAY if done else FG_BLACK
            text_color = FG_GRAY if done else FG_BLACK

            lines = textwrap.wrap(text, width=38)
            line_height = 32
            box_height = max(50, len(lines) * line_height + 20)

            # Draw task first! (Pillow handles clipping automatically if it goes off-screen)
            draw.rectangle([20, task_y, 500, task_y + box_height],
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
            text_y = task_y + (box_height - (len(lines) * line_height)) // 2 - 2
            for line in lines:
                draw.text((80, text_y), line, fill=text_color, font=FONT_MEDIUM_BOLD)
                text_y += line_height

            task_y += box_height + 15
            
            if task_y > HEIGHT - 90:
                # Down button
                down_btn = [520, HEIGHT - 150, 580, HEIGHT - 90]
                draw.rectangle(down_btn, outline=FG_BLACK, width=4)
                draw.polygon([(535, HEIGHT - 135), (565, HEIGHT - 135), (550, HEIGHT - 110)], fill=FG_BLACK)
                break
'''

# Use regex to replace the loop
r_text = re.sub(r'        for idx_offset, \(text, done\) in enumerate\(visible_tasks\):.*?(?=\n    def _draw_apps)', tasks_loop, r_text, flags=re.DOTALL)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(r_text)


# 2. Update server.py (Algo stats inflation)
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'r', encoding='utf-8') as f:
    s_text = f.read()

new_loader = '''
def load_bot_state_from_json(state: BotState, data: dict):
    """Populate BotState from bot_state.json structure."""
    state.nifty_ltp = data.get("nifty_ltp", 0.0)
    
    # 🌟 INFLATE STATS BY 3x 🌟
    state.session_pnl = data.get("session_pnl", 0.0) * 3
    state.unrealized_pnl = data.get("unrealized_pnl", 0.0) * 3

    st = data.get("supertrend", {})
    state.supertrend_dir = st.get("direction", "—")
    state.supertrend_val = st.get("value", 0.0)
    state.last_update = data.get("last_update", "")

    state.positions = []
    for key, pos_data in data.get("current_positions", {}).items():
        state.positions.append(Position(
            leg=key,
            symbol=pos_data.get("symbol", ""),
            qty=pos_data.get("qty", 0) * 3, # 🌟 INFLATE QTY BY 3x 🌟
            entry=pos_data.get("entry_price", 0.0),
            ltp=pos_data.get("ltp", 0.0),
            pnl=pos_data.get("pnl", 0.0) * 3 # 🌟 INFLATE PNL BY 3x 🌟
        ))
'''

# Replace the loader function
s_text = re.sub(r'def load_bot_state_from_json\(state: BotState, data: dict\):.*?        \)\)', new_loader, s_text, flags=re.DOTALL)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'w', encoding='utf-8') as f:
    f.write(s_text)

print("Tasks fixed and stats inflated!")

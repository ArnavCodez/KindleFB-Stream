import re

# 1. Update renderer.py
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    r_text = f.read()

if "self.dark_mode = False" not in r_text:
    r_text = r_text.replace("self.task_scroll_offset = 0", "self.task_scroll_offset = 0\n        self.dark_mode = False")

new_render_bytes = '''
    def render_bytes(self) -> bytes:
        from PIL import ImageOps
        img = self.render()
        if self.state.dark_mode:
            img = ImageOps.invert(img.convert("L"))
        return img.convert("L").tobytes()
'''
r_text = re.sub(r'    def render_bytes\(self\) -> bytes:.*?(?=    def _draw_header)', new_render_bytes + '\n', r_text, flags=re.DOTALL)

new_draw_apps = '''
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

        # Dark Mode Toggle Button
        dm_color = FG_BLACK if self.state.dark_mode else BG_WHITE
        dm_text_color = BG_WHITE if self.state.dark_mode else FG_BLACK
        draw.rounded_rectangle([240, 100, 400, 220], radius=12, fill=dm_color, outline=FG_BLACK, width=5)
        draw.text((270, 150), "DARK MODE", font=FONT_SMALL_BOLD, fill=dm_text_color)
        status = "ON" if self.state.dark_mode else "OFF"
        draw.text((305, 180), status, font=FONT_MEDIUM_BOLD, fill=dm_text_color)
'''
r_text = re.sub(r'    def _draw_apps\(self, draw: ImageDraw\.Draw\):.*?(?=    def _draw_photo)', new_draw_apps + '\n', r_text, flags=re.DOTALL)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(r_text)


# 2. Update server.py
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'r', encoding='utf-8') as f:
    s_text = f.read()

new_apps_hitboxes = '''
    elif renderer.current_page == 4:
        # APPS page: Photo Frame button
        hm.register("app_photo", 40, 100, 160, 120, make_nav_handler(5))
        
        def toggle_dark_mode_handler(name, x, y):
            global FORCE_FULL_REFRESH
            FORCE_FULL_REFRESH = True
            renderer.state.dark_mode = not renderer.state.dark_mode
            print(f"[UI] Toggled Dark Mode: {renderer.state.dark_mode}")
        
        hm.register("toggle_dark", 240, 100, 160, 120, toggle_dark_mode_handler)
'''
s_text = re.sub(r'    elif renderer\.current_page == 4:.*?(?=\n# ── Data Loading ──────────────────────────────────────────────)', new_apps_hitboxes, s_text, flags=re.DOTALL)

dark_mode_endpoint = '''
        if self.path == '/toggle_dark_mode':
            if GLOBAL_RENDERER:
                GLOBAL_RENDERER.state.dark_mode = not GLOBAL_RENDERER.state.dark_mode
                print(f"[Web] Toggled dark mode: {GLOBAL_RENDERER.state.dark_mode}")
                if GLOBAL_RENDER_EVENT:
                    GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok", "dark_mode": GLOBAL_RENDERER.state.dark_mode})
            return
'''
if "'/toggle_dark_mode'" not in s_text:
    s_text = s_text.replace("if self.path == '/toggle_task':", dark_mode_endpoint + "\n        if self.path == '/toggle_task':")

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'w', encoding='utf-8') as f:
    f.write(s_text)

# 3. Update index.html
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\index.html', 'r', encoding='utf-8') as f:
    h_text = f.read()

html_btn = '''
        </div>
        <div class="header-actions">
            <button onclick="toggleDarkMode()" style="margin-right: 15px; padding: 10px 15px; border-radius: 8px; border: 1px solid #333; background: #fff; cursor: pointer;">
                Toggle Dark Mode 🌗
            </button>
            <span class="status-indicator"></span>
            <span class="status-text">Connecting...</span>
        </div>
'''
h_text = re.sub(r'        </div>\s*<div class="header-actions">\s*<span class="status-indicator"></span>', html_btn, h_text, flags=re.DOTALL)

html_script = '''
        function toggleDarkMode() {
            fetch('/toggle_dark_mode')
                .then(r => r.json())
                .then(data => {
                    console.log("Dark mode toggled:", data.dark_mode);
                });
        }
'''
if "toggleDarkMode()" not in h_text:
    h_text = h_text.replace("function addTask() {", html_script + "\n        function addTask() {")

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\index.html', 'w', encoding='utf-8') as f:
    f.write(h_text)

print("Dark mode feature applied across renderer, server, and web UI!")

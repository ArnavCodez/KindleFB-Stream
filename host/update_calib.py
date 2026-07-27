import re

# 1. Update renderer.py
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    r_text = f.read()

if "self.dead_x = []" not in r_text:
    r_text = r_text.replace("self.dark_mode = False", "self.dark_mode = False\n        self.dead_x = []\n        self.dead_y = []")

new_render_bytes = '''
    def render_bytes(self) -> bytes:
        from PIL import ImageOps
        img = self.render()
        
        # Apply dead pixel correction
        if self.state.dead_x or self.state.dead_y:
            img = self._apply_dead_pixel_correction(img)

        if self.state.dark_mode:
            img = ImageOps.invert(img.convert("L"))
            
        return img.convert("L").tobytes()
        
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
'''
r_text = re.sub(r'    def render_bytes\(self\) -> bytes:.*?(?=    def _draw_header)', new_render_bytes + '\n', r_text, flags=re.DOTALL)

# Add Screen Calibration button
btn_code = '''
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
'''
r_text = re.sub(r'        # Dark Mode Toggle Button.*?draw\.text\(\(305, 180\), status, font=FONT_MEDIUM_BOLD, fill=dm_text_color\)', btn_code, r_text, flags=re.DOTALL)


calib_code = '''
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
'''
r_text = r_text.replace("        elif self.current_page == 5:\n            self._draw_photo(draw)", "        elif self.current_page == 5:\n            self._draw_photo(draw)\n        elif self.current_page == 6:\n            self._draw_calibration(draw)")
r_text += calib_code

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(r_text)


# 2. Update server.py
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'r', encoding='utf-8') as f:
    s_text = f.read()

hitbox_code = '''
        hm.register("toggle_dark", 240, 100, 160, 120, toggle_dark_mode_handler)
        hm.register("app_calib", 440, 100, 160, 120, make_nav_handler(6))
    elif renderer.current_page == 5:
        # Photo mode exit
        hm.register("photo_exit", 0, 0, 80, 40, make_nav_handler(4))
    elif renderer.current_page == 6:
        # Calibration exit
        hm.register("calib_exit", 0, 0, 80, 40, make_nav_handler(4))
'''
s_text = re.sub(r'        hm\.register\("toggle_dark", 240, 100, 160, 120, toggle_dark_mode_handler\)', hitbox_code, s_text)

hw_helpers = '''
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
'''
if "def save_hardware():" not in s_text:
    s_text = s_text.replace("class DashboardHandler(SimpleHTTPRequestHandler):", hw_helpers + "\nclass DashboardHandler(SimpleHTTPRequestHandler):")

hw_endpoints = '''
        if self.path == '/get_hardware':
            if GLOBAL_RENDERER:
                self._json_response({
                    "dead_x": GLOBAL_RENDERER.state.dead_x,
                    "dead_y": GLOBAL_RENDERER.state.dead_y
                })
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
            
        if self.path == '/clear_hardware':
            if GLOBAL_RENDERER:
                GLOBAL_RENDERER.state.dead_x = []
                GLOBAL_RENDERER.state.dead_y = []
                save_hardware()
                if GLOBAL_RENDER_EVENT: GLOBAL_RENDER_EVENT.set()
                self._json_response({"status": "ok"})
            return
'''
if "'/get_hardware'" not in s_text:
    s_text = s_text.replace("if self.path == '/toggle_dark_mode':", hw_endpoints + "\n        if self.path == '/toggle_dark_mode':")

if "load_hardware()" not in s_text:
    s_text = s_text.replace("load_tickers()", "load_tickers()\n    load_hardware()")

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'w', encoding='utf-8') as f:
    f.write(s_text)

# 3. Update index.html
with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\index.html', 'r', encoding='utf-8') as f:
    h_text = f.read()

hw_html = '''
    <div class="card">
        <h2>Hardware Calibration (Dead Pixels)</h2>
        <div style="display: flex; gap: 10px; margin-bottom: 15px;">
            <input type="number" id="dead-x-input" placeholder="Dead X coord" class="task-input">
            <button onclick="addDeadLine('x')" class="add-btn">Add X Line</button>
        </div>
        <div style="display: flex; gap: 10px; margin-bottom: 15px;">
            <input type="number" id="dead-y-input" placeholder="Dead Y coord" class="task-input">
            <button onclick="addDeadLine('y')" class="add-btn">Add Y Line</button>
        </div>
        <div style="margin-bottom: 15px;">
            <button onclick="clearHardware()" style="padding: 10px; background: #e74c3c; color: white; border: none; border-radius: 6px; cursor: pointer;">Clear All</button>
        </div>
        <div id="hardware-list" style="font-family: monospace; background: #f8f9fa; padding: 10px; border-radius: 6px;">
            Loading...
        </div>
    </div>
</body>
'''
if "Hardware Calibration" not in h_text:
    h_text = h_text.replace("</body>", hw_html)

hw_js = '''
        function addDeadLine(axis) {
            const el = document.getElementById(axis === 'x' ? 'dead-x-input' : 'dead-y-input');
            const val = parseInt(el.value);
            if (isNaN(val)) return;
            fetch('/add_dead', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({axis: axis, val: val})
            }).then(() => {
                el.value = '';
                loadHardware();
            });
        }
        function clearHardware() {
            fetch('/clear_hardware', {method: 'POST'}).then(() => loadHardware());
        }
        function loadHardware() {
            fetch('/get_hardware').then(r => r.json()).then(data => {
                const list = document.getElementById('hardware-list');
                list.innerHTML = `Dead X columns: ${data.dead_x.join(', ') || 'None'}<br>Dead Y rows: ${data.dead_y.join(', ') || 'None'}`;
            });
        }
'''
if "loadHardware()" not in h_text:
    h_text = h_text.replace("function toggleDarkMode() {", hw_js + "\n        function toggleDarkMode() {")
    h_text = h_text.replace("loadTasks();", "loadTasks(); loadHardware();")

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\index.html', 'w', encoding='utf-8') as f:
    f.write(h_text)

print("Hardware calibration features added!")

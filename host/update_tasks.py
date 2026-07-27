import re
import os

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    r_text = f.read()

new_draw_tasks = '''
    def _draw_tasks(self, draw: ImageDraw.Draw):
        import textwrap
        content_top = 48

        draw.text((20, content_top + 5), "SYSTEM & OPERATIONAL TASKS",
                  fill=FG_BLACK, font=FONT_SMALL_BOLD)
        draw.line([20, content_top + 22, WIDTH - 20, content_top + 22],
                  fill=FG_BLACK, width=4)

        if not self.state.tasks:
            draw.text((20, content_top + 50), "No tasks loaded.",
                      fill=FG_GRAY, font=FONT_NORMAL)
            return

        task_y = content_top + 35
        for text, done in self.state.tasks:
            border_color = FG_GRAY if done else FG_BLACK
            text_color = FG_GRAY if done else FG_BLACK

            lines = textwrap.wrap(text, width=35)
            line_height = 42
            box_height = max(50, len(lines) * line_height + 20)

            draw.rectangle([20, task_y, WIDTH - 20, task_y + box_height],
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
                draw.text((80, text_y), line, fill=text_color, font=FONT_LARGE_BOLD)
                text_y += line_height

            task_y += box_height + 15
'''

# Replace the whole _draw_tasks method
r_text = re.sub(r'    def _draw_tasks\(self, draw: ImageDraw\.Draw\):.*?(?=    def _draw_apps)', new_draw_tasks + '\n', r_text, flags=re.DOTALL)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(r_text)


with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'r', encoding='utf-8') as f:
    s_text = f.read()

tasks_helpers = '''
TASKS_FILE = "tasks.json"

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
        except Exception as e:
            print(f"Error loading tasks: {e}")

'''

if "def save_tasks():" not in s_text:
    s_text = s_text.replace("class DashboardHandler(SimpleHTTPRequestHandler):", tasks_helpers + "class DashboardHandler(SimpleHTTPRequestHandler):")

s_text = s_text.replace("GLOBAL_RENDERER.state.tasks.append((task_text, False))\n                    print(f\"[Web] Added task: {task_text}\")", "GLOBAL_RENDERER.state.tasks.append((task_text, False))\n                    save_tasks()\n                    print(f\"[Web] Added task: {task_text}\")")
s_text = s_text.replace("GLOBAL_RENDERER.state.tasks[idx] = (new_text, done)\n                    print(f\"[Web] Edited task {idx}: {new_text}\")", "GLOBAL_RENDERER.state.tasks[idx] = (new_text, done)\n                    save_tasks()\n                    print(f\"[Web] Edited task {idx}: {new_text}\")")
s_text = s_text.replace("removed = GLOBAL_RENDERER.state.tasks.pop(idx)\n                    print(f\"[Web] Deleted task {idx}: {removed[0]}\")", "removed = GLOBAL_RENDERER.state.tasks.pop(idx)\n                    save_tasks()\n                    print(f\"[Web] Deleted task {idx}: {removed[0]}\")")
s_text = s_text.replace("GLOBAL_RENDERER.state.tasks[idx] = (text, not done)\n                    print(f\"[Web] Toggled task {idx}: done={not done}\")", "GLOBAL_RENDERER.state.tasks[idx] = (text, not done)\n                    save_tasks()\n                    print(f\"[Web] Toggled task {idx}: done={not done}\")")

if "load_tasks()" not in s_text:
    s_text = s_text.replace("GLOBAL_RENDERER = DashboardRenderer()", "GLOBAL_RENDERER = DashboardRenderer()\n    load_tasks()")

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'w', encoding='utf-8') as f:
    f.write(s_text)

print("Tasks update applied to renderer.py and server.py")

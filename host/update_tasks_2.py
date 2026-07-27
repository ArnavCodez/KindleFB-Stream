import re
import os

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    r_text = f.read()

if "self.task_scroll_offset = 0" not in r_text:
    r_text = r_text.replace("self.tasks: list[tuple[str, bool]] = []", "self.tasks: list[tuple[str, bool]] = []\n        self.task_scroll_offset = 0")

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

        # Up button
        if self.state.task_scroll_offset > 0:
            up_btn = [520, content_top + 30, 580, content_top + 90]
            draw.rectangle(up_btn, outline=FG_BLACK, width=4)
            draw.polygon([(550, content_top + 45), (535, content_top + 70), (565, content_top + 70)], fill=FG_BLACK)

        task_y = content_top + 35
        visible_tasks = self.state.tasks[self.state.task_scroll_offset:]
        
        for idx_offset, (text, done) in enumerate(visible_tasks):
            border_color = FG_GRAY if done else FG_BLACK
            text_color = FG_GRAY if done else FG_BLACK

            lines = textwrap.wrap(text, width=38)
            line_height = 32
            box_height = max(50, len(lines) * line_height + 20)

            if task_y + box_height > HEIGHT - 90:
                # Down button
                down_btn = [520, HEIGHT - 150, 580, HEIGHT - 90]
                draw.rectangle(down_btn, outline=FG_BLACK, width=4)
                draw.polygon([(535, HEIGHT - 135), (565, HEIGHT - 135), (550, HEIGHT - 110)], fill=FG_BLACK)
                break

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
'''

# Replace the whole _draw_tasks method
r_text = re.sub(r'    def _draw_tasks\(self, draw: ImageDraw\.Draw\):.*?(?=    def _draw_apps)', new_draw_tasks + '\n', r_text, flags=re.DOTALL)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(r_text)


with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'r', encoding='utf-8') as f:
    s_text = f.read()

new_hitbox_tasks = '''
    if renderer.current_page == 3:
        import textwrap
        content_top = 48
        task_y = content_top + 35
        visible_tasks = renderer.state.tasks[renderer.state.task_scroll_offset:]

        for idx_offset, (text, done) in enumerate(visible_tasks):
            actual_idx = renderer.state.task_scroll_offset + idx_offset
            
            lines = textwrap.wrap(text, width=38)
            line_height = 32
            box_height = max(50, len(lines) * line_height + 20)

            if task_y + box_height > 600 - 90:  # HEIGHT - 90 (using 600 as HEIGHT wait, WIDTH is 600, HEIGHT is 800!)
                def make_scroll_down():
                    def handler(name, x, y):
                        global FORCE_FULL_REFRESH
                        FORCE_FULL_REFRESH = True
                        renderer.state.task_scroll_offset += 1
                        print("[TASK] Scrolled DOWN")
                    return handler
                hm.register("scroll_down", 510, 800 - 160, 80, 80, make_scroll_down())
                break

            def make_task_toggle(task_idx):
                def handler(name, x, y):
                    global FORCE_FULL_REFRESH
                    FORCE_FULL_REFRESH = True
                    if task_idx < len(renderer.state.tasks):
                        t, d = renderer.state.tasks[task_idx]
                        renderer.state.tasks[task_idx] = (t, not d)
                        save_tasks()
                        print(f"[TASK] Toggled task {task_idx}: done={not d}")
                return handler

            hm.register(f"task_{actual_idx}", 20, task_y, 490, box_height, make_task_toggle(actual_idx))
            task_y += box_height + 15

        if renderer.state.task_scroll_offset > 0:
            def make_scroll_up():
                def handler(name, x, y):
                    global FORCE_FULL_REFRESH
                    FORCE_FULL_REFRESH = True
                    renderer.state.task_scroll_offset = max(0, renderer.state.task_scroll_offset - 1)
                    print("[TASK] Scrolled UP")
                return handler
            hm.register("scroll_up", 510, content_top + 20, 80, 80, make_scroll_up())
'''

# Replace the hitbox tasks section in server.py
# The block starts with "    if renderer.current_page == 3:"
s_text = re.sub(r'    if renderer\.current_page == 3:.*?(?=    elif renderer\.current_page == 4:)', new_hitbox_tasks, s_text, flags=re.DOTALL)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\server.py', 'w', encoding='utf-8') as f:
    f.write(s_text)

print("Scrolling and font size updates applied!")

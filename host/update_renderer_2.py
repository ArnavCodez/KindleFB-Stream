import re

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add pilmoji import if not present
if "from pilmoji import Pilmoji" not in text:
    text = text.replace("import time", "import time\nfrom pilmoji import Pilmoji")

# Fix Nifty overlapping
text = text.replace('draw.text((20, content_top + 45), nifty_str,', 'draw.text((20, content_top + 50), nifty_str,')
text = text.replace('draw.text((20, content_top + 95), change_str,', 'draw.text((20, content_top + 130), change_str,')
text = text.replace('commo_y = content_top + 140', 'commo_y = content_top + 175')

# We need to pass Pilmoji to _draw_overview. Let's just instantiate it inside _draw_overview!
# ImageDraw has `im` property in Pillow! (draw.im)
# But Pilmoji expects the Image object itself.
# We can just change the signature or use a global reference?
# Let's change Pilmoji instantiation to use the underlying image.
# Actually, the draw object has `_image` which is a weakref or internal. Wait!
# The simplest way is to pass `img` down. Let's change `def _draw_overview(self, draw: ImageDraw.Draw):` to `def _draw_overview(self, draw: ImageDraw.Draw, img=None):`
if 'def _draw_overview(self, draw: ImageDraw.Draw):' in text:
    text = text.replace('def _draw_overview(self, draw: ImageDraw.Draw):', 'def _draw_overview(self, draw: ImageDraw.Draw, img=None):')
    text = text.replace('self._draw_overview(draw)', 'self._draw_overview(draw, img)')

# Change commodity text rendering to use Pilmoji
commo_old = '''
            draw.text((bx + 10, by + 8), name,
                      fill=FG_BLACK, font=FONT_SMALL_BOLD)
'''
commo_new = '''
            if img:
                with Pilmoji(img) as pilmoji:
                    pilmoji.text((bx + 10, by + 8), name, fill=FG_BLACK, font=FONT_SMALL_BOLD)
            else:
                draw.text((bx + 10, by + 8), name, fill=FG_BLACK, font=FONT_SMALL_BOLD)
'''
text = text.replace(commo_old.strip(), commo_new.strip())

# Fix Tasks page bold text
task_old = 'draw.text((65, task_y + 12), text, fill=FG_BLACK, font=FONT_NORMAL)'
task_new = 'draw.text((65, task_y + 12), text, fill=FG_BLACK, font=FONT_NORMAL_BOLD)'
text = text.replace(task_old, task_new)

with open(r'd:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream\host\renderer.py', 'w', encoding='utf-8') as f:
    f.write(text)
print("Phase 2 update applied to renderer.py")

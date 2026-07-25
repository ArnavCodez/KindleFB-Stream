"""
hitbox.py — Touch Hitbox Manager for KindleFB-Stream

The host renders the UI, so only the host knows where buttons are.
When the Kindle sends raw TAP(x, y) events, this module resolves
which UI element was tapped.

Usage:
    hm = HitboxManager()
    hm.register("nav_overview", 0, 545, 160, 55, on_nav_overview)
    hm.register("nav_markets",  160, 545, 160, 55, on_nav_markets)

    # When a tap arrives from the Kindle:
    hm.resolve(tap_x, tap_y)
"""


class Hitbox:
    """A rectangular region on screen tied to a callback."""

    __slots__ = ("name", "x", "y", "w", "h", "callback")

    def __init__(self, name: str, x: int, y: int, w: int, h: int, callback):
        self.name = name
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.callback = callback

    def contains(self, px: int, py: int) -> bool:
        return (self.x <= px < self.x + self.w and
                self.y <= py < self.y + self.h)

    def __repr__(self):
        return f"Hitbox({self.name!r}, {self.x},{self.y} {self.w}x{self.h})"


class HitboxManager:
    """Maintains the set of active hitboxes and resolves taps."""

    def __init__(self):
        self._boxes: list[Hitbox] = []

    def clear(self):
        """Remove all hitboxes (call when switching pages)."""
        self._boxes.clear()

    def register(self, name: str, x: int, y: int, w: int, h: int, callback):
        """Register a rectangular hitbox with a callback function."""
        self._boxes.append(Hitbox(name, x, y, w, h, callback))

    def unregister(self, name: str):
        """Remove a hitbox by name."""
        self._boxes = [b for b in self._boxes if b.name != name]

    def resolve(self, px: int, py: int) -> bool:
        """
        Check if (px, py) falls inside any hitbox.
        If yes, call its callback and return True.
        Hitboxes are checked in reverse order (last registered = top layer).
        """
        for box in reversed(self._boxes):
            if box.contains(px, py):
                try:
                    box.callback(box.name, px, py)
                except Exception as e:
                    print(f"[HitboxManager] Error in callback for {box.name}: {e}")
                return True
        return False

    def resolve_swipe(self, x1: int, y1: int, x2: int, y2: int) -> str:
        """
        Determine swipe direction from start to end coordinates.
        Returns: 'left', 'right', 'up', 'down', or 'none'
        """
        dx = x2 - x1
        dy = y2 - y1

        if abs(dx) > abs(dy):
            return "right" if dx > 0 else "left"
        elif abs(dy) > abs(dx):
            return "down" if dy > 0 else "up"
        return "none"

    def dump(self):
        """Debug: print all registered hitboxes."""
        for b in self._boxes:
            print(f"  {b}")

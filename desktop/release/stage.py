"""Drawing and motion kit for the portable widgets. Standard library only.

Tk's canvas draws jagged shapes and has no transparency on Windows, so every curve here is rasterised once
into a small antialiased PNG and cached. On top of that sit the tween clock, clickable canvas areas, and the
living background: sky, hills, a swaying plant, the real moon phase and fireflies.
"""
import datetime as dt
import math
from pathlib import Path
import random
import struct
import sys
import time
import tkinter as tk
import zipfile
import zlib

ART = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "art"
GROW, SWAY = 14, 24  # Frames per plant strip, as drawn by desktop/art-source/build_art.mjs.
SWAY_SECONDS = 6.0
AMBIENT_MS, FRAME_MS = 85, 15


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    """The colour `t` of the way from a to b."""
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(rgb(a), rgb(b)))


def clamp(value, low=0.0, high=1.0):
    return low if value < low else high if value > high else value


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return t * t * (3 - 2 * t)


def spring(t):
    """Overshoots a little, then settles."""
    return 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2


def moon_phase(day):
    """0 is new moon, 0.5 full moon, measured from the new moon of 6 January 2000."""
    noon = dt.datetime(day.year, day.month, day.day, 12)
    return ((noon - dt.datetime(2000, 1, 6, 18, 14)).total_seconds() / 86400 / 29.530588853) % 1


# ---- sprites -----------------------------------------------------------------------------------

def png(width, height, rows):
    """rows: one bytes object of RGBA pixels per line."""
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    raw = b"".join(b"\0" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def segment_distance(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    length = dx * dx + dy * dy
    t = clamp(((px - x0) * dx + (py - y0) * dy) / length) if length else 0
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)


def arc(cx, cy, r, start, end, steps=14):
    return [(cx + r * math.cos(math.radians(start + (end - start) * i / steps)),
             cy + r * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]


# Line icons on a 24 unit grid, in the style of the lucide set the website uses.
ICONS = {
    "sync": [arc(12, 12, 8, -160, -20), arc(12, 12, 8, 20, 160), [(20.5, 4.5), (20, 9.4), (15.2, 9)], [(3.5, 19.5), (4, 14.6), (8.8, 15)]],
    "sun": [arc(12, 12, 4, 0, 360)] + [[(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.4 * math.cos(a), 12 + 9.4 * math.sin(a))]
                                      for a in (i * math.pi / 4 for i in range(8))],
    "moon": [arc(12, 12, 9, 0, 270, 24) + arc(16.65, 7.35, 6.36, 223, 47, 14)],
    "settings": [[(4, 7), (12, 7)], [(18, 7), (20, 7)], arc(15, 7, 2.6, 0, 360), [(4, 17), (6, 17)], [(12, 17), (20, 17)], arc(9, 17, 2.6, 0, 360)],
    "left": [[(14.5, 6), (8.5, 12), (14.5, 18)]],
    "right": [[(9.5, 6), (15.5, 12), (9.5, 18)]],
    "out": [[(7, 17), (17, 7)], [(8.5, 7), (17, 7), (17, 15.5)]],
    "plus": [[(12, 5.5), (12, 18.5)], [(5.5, 12), (18.5, 12)]],
}


class Sprites:
    """Makes and caches PhotoImages. Tk images vanish when Python drops them, so the cache also keeps them alive."""

    def __init__(self, root):
        self.root, self.cache, self.pictures = root, {}, {}

    def make(self, key, build):
        if key not in self.cache:
            width, height, rows = build()
            self.cache[key] = tk.PhotoImage(master=self.root, data=png(width, height, rows))
        return self.cache[key]

    def art(self, name):
        if name not in self.pictures:
            self.pictures[name] = tk.PhotoImage(master=self.root, file=str(ART / f"{name}.png"))
        return self.pictures[name]

    def frame(self, name, index):
        """One drawing of a plant, read the first time it is needed."""
        key = (name, index)
        if key not in self.pictures:
            with zipfile.ZipFile(ART / f"{name}.zip") as archive:
                self.pictures[key] = tk.PhotoImage(master=self.root, data=archive.read(f"{index:02}.png"))
        return self.pictures[key]

    def sweep(self, canvases):
        """Drop cached sprites no canvas shows any more (resizing makes many one-off sizes)."""
        if len(self.cache) < 700:
            return
        used = {canvas.itemcget(item, "image") for canvas in canvases for item in canvas.find_all() if canvas.type(item) == "image"}
        self.cache = {key: image for key, image in self.cache.items() if str(image) in used}

    def panel(self, width, height, radius, fill=None, alpha=1.0, line=None, line_alpha=1.0, line_width=1.0):
        """A rounded rectangle; radius = width / 2 makes a disc. Leave both colours out for an empty spacer."""
        width, height = max(1, round(width)), max(1, round(height))
        radius = min(radius, width / 2, height / 2)
        alpha, line_alpha = round(alpha, 2), round(line_alpha, 2)

        def build():
            f, l = rgb(fill or "#000000"), rgb(line or "#000000")
            fa, la = alpha if fill else 0.0, line_alpha if line else 0.0
            stroke = line_width if line else 0.0

            def pixel(x, y):
                cx, cy = min(x + 0.5, width - x - 0.5), min(y + 0.5, height - y - 0.5)
                inside = radius - math.hypot(radius - cx, radius - cy) if cx < radius and cy < radius else min(cx, cy)
                outer, inner = clamp(inside + 0.5), clamp(inside - stroke + 0.5)
                a_line, a_fill = (outer - inner) * la, inner * fa
                a = a_line + a_fill
                if a <= 0.002:
                    return b"\0\0\0\0"
                return bytes(round((l[i] * a_line + f[i] * a_fill) / a) for i in range(3)) + bytes((round(a * 255),))

            edge = min(math.ceil(max(radius, stroke) + 1), (width + 1) // 2)
            band = min(math.ceil(max(radius, stroke) + 1), (height + 1) // 2)

            def row(y):
                left = [pixel(x, y) for x in range(edge)]
                middle = pixel(width // 2, y) * max(0, width - 2 * edge)
                right = left[::-1] if width >= 2 * edge else left[:width - edge][::-1]
                return b"".join(left) + middle + b"".join(right)

            top = [row(y) for y in range(band)]
            centre = [row(height // 2)] * max(0, height - 2 * band)
            return width, height, top + centre + (top[::-1] if height >= 2 * band else top[:height - band][::-1])
        return self.make(("panel", width, height, radius, fill, alpha, line, line_alpha, line_width), build)

    def glow(self, size, colour, alpha, core=0.0):
        """A soft round light, with an optional bright centre."""
        alpha = round(alpha, 2)

        def build():
            r, g, b = rgb(colour)
            rows = []
            for y in range(size):
                line = bytearray()
                for x in range(size):
                    d = math.hypot(x + 0.5 - size / 2, y + 0.5 - size / 2) / (size / 2)
                    a = alpha * clamp(1 - d) ** 2.2
                    if core:
                        a = max(a, clamp(alpha * 1.5) * clamp((core - d) * size / 2 + 0.5))
                    line += bytes((r, g, b, round(clamp(a) * 255)))
                rows.append(bytes(line))
            return size, size, rows
        return self.make(("glow", size, colour, alpha, core), build)

    def strokes(self, key, size, paths, width, colour, alpha=1.0, turn=0):
        """Round-capped lines. Coordinates are on a 24 unit grid; `turn` rotates them clockwise in degrees."""
        def build():
            r, g, b = rgb(colour)
            c, s, k = math.cos(math.radians(turn)), math.sin(math.radians(turn)), size / 24
            lines = [[((12 + (x - 12) * c - (y - 12) * s) * k, (12 + (x - 12) * s + (y - 12) * c) * k) for x, y in path] for path in paths]
            segments = [(*p, *q) for line in lines for p, q in zip(line, line[1:])]
            rows = []
            for y in range(size):
                row = bytearray()
                for x in range(size):
                    d = min((segment_distance(x + 0.5, y + 0.5, *segment) for segment in segments), default=99)
                    row += bytes((r, g, b, round(alpha * 255 * clamp(width / 2 - d + 0.5))))
                rows.append(bytes(row))
            return size, size, rows
        return self.make(("strokes", key, size, width, colour, alpha, turn), build)

    def icon(self, name, colour, size=18, turn=0, alpha=1.0):
        return self.strokes(name, size, ICONS[name], 1.5 * size / 18, colour, alpha, round(turn / 15) * 15 % 360)

    def tick(self, size, colour, progress, alpha=1.0):
        """A check mark drawn up to `progress`."""
        progress = round(progress, 1)
        first, second = clamp(progress / 0.4), clamp((progress - 0.4) / 0.6)
        points = [(7.2, 12.4), (7.2 + 3.4 * first, 12.4 + 3.4 * first)]
        if second:
            points.append((10.6 + 6.6 * second, 15.8 - 7.2 * second))
        return self.strokes(("tick", progress), size, [points], 1.9, colour, alpha=alpha if progress else 0.0)

    def leaf(self, colour, angle, alpha):
        angle, alpha = round(angle / 20) * 20 % 360, round(alpha, 1)

        def build():
            size, (r, g, b) = 14, rgb(colour)
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            rows = []
            for y in range(size):
                row = bytearray()
                for x in range(size):
                    u, v = (x + 0.5 - 7) * c + (y + 0.5 - 7) * s, (y + 0.5 - 7) * c - (x + 0.5 - 7) * s
                    half = 2.3 * max(0.0, 1 - (u / 6.3) ** 2)
                    shade = 0.8 if v > 0 else 1.0
                    row += bytes((round(r * shade), round(g * shade), round(b * shade), round(255 * alpha * clamp(half - abs(v) + 0.5 if abs(u) < 6.3 else 0))))
                rows.append(bytes(row))
            return size, size, rows
        return self.make(("leaf", colour, angle, alpha), build)

    def moon(self, phase, size, lit, shade, shade_alpha, relief):
        phase = round(phase * 60) / 60 % 1

        def build():
            bright, dim = rgb(lit), rgb(shade)
            seas = [(-0.32, -0.30, 0.30), (0.22, -0.38, 0.20), (0.36, 0.05, 0.24), (-0.10, 0.12, 0.18), (-0.45, 0.26, 0.17), (0.12, 0.52, 0.15)]
            bend, radius = math.cos(2 * math.pi * phase), size / 2 - 0.5
            c, s = math.cos(math.radians(-24)), math.sin(math.radians(-24))
            rows = []
            for j in range(size):
                row = bytearray()
                for i in range(size):
                    x, y = (i + 0.5 - size / 2) / radius, (j + 0.5 - size / 2) / radius
                    d = math.hypot(x, y)
                    cover = clamp((1 - d) * radius + 0.5)
                    if not cover:
                        row += b"\0\0\0\0"
                        continue
                    u, v = x * c + y * s, y * c - x * s
                    limb = math.sqrt(max(0.0, 1 - v * v))
                    light = clamp(((u - bend * limb) if phase <= 0.5 else (-u - bend * limb)) * radius / 1.6 + 0.5)
                    tone = 1 - sum(relief * clamp((r - math.hypot(x - a, y - b)) / 0.12) for a, b, r in seas) - 0.10 * d ** 4
                    a = light + (1 - light) * shade_alpha
                    row += bytes(round(clamp((bright[k] * tone * light + dim[k] * (1 - light) * shade_alpha) / a, 0, 255)) for k in range(3))
                    row.append(round(255 * a * cover))
                rows.append(bytes(row))
            return size, size, rows
        return self.make(("moon", phase, size, lit, shade, shade_alpha, relief), build)


# ---- motion ------------------------------------------------------------------------------------

class Motion:
    """One clock for everything that moves. With motion off, every change lands on its final state at once."""

    def __init__(self, root, enabled=True):
        self.root, self.enabled = root, enabled
        self.tweens, self.ambient = [], []
        self.last_ambient = 0.0
        self.root.after(FRAME_MS, self.tick)

    def run(self, seconds, step, delay=0.0, ease=ease_out, done=None, key=None):
        if key is not None:
            self.stop(key)
        if not self.enabled:
            step(1.0)
            if done:
                done()
            return
        self.tweens.append((time.monotonic() + delay, seconds, step, ease, done, key))

    def stop(self, key):
        self.tweens = [tween for tween in self.tweens if tween[5] != key]

    def finish(self, key):
        """Jump to the end now. Relative moves must land before anything else positions the same items."""
        for tween in [tween for tween in self.tweens if tween[5] == key]:
            self.tweens.remove(tween)
            tween[2](1.0)
            if tween[4]:
                tween[4]()

    def running(self, key):
        return any(tween[5] == key for tween in self.tweens)

    def later(self, seconds, action):
        self.run(0.001, lambda _: None, delay=seconds, done=action)

    def tick(self):
        now = time.monotonic()
        current, self.tweens = self.tweens, []
        for tween in current:
            start, seconds, step, ease, done, _key = tween
            if now < start:
                self.tweens.append(tween)
                continue
            t = clamp((now - start) / seconds)
            try:
                step(1.0 if t >= 1 else ease(t))
                if t < 1:
                    self.tweens.append(tween)
                elif done:
                    done()
            except tk.TclError:
                pass  # Its window was rebuilt or closed while it was moving.
        if self.enabled and now - self.last_ambient >= AMBIENT_MS / 1000:
            self.last_ambient = now
            for paint in list(self.ambient):
                try:
                    paint(now)
                except tk.TclError:
                    self.ambient.remove(paint)
        self.root.after(FRAME_MS if self.tweens else AMBIENT_MS if self.enabled else 400, self.tick)


# ---- clickable canvas --------------------------------------------------------------------------

class Surface:
    """A canvas with clickable areas. Items tagged "content" scroll; the background stays where it is."""

    def __init__(self, motion, sprites, parent, paper, **options):
        self.motion, self.sprites, self.paper = motion, sprites, paper
        self.cv = tk.Canvas(parent, bg=paper, highlightthickness=0, bd=0, **options)
        self.spots, self.hot, self.pressed = [], None, None
        self.faders = {}  # item -> function(alpha) giving its image, for sprites that fade in
        self.scroll, self.reach, self.target = 0.0, 0.0, 0.0
        self.width, self.height = 1, 1
        self.thumb = None
        self.cv.bind("<Motion>", self._move)
        self.cv.bind("<Leave>", lambda _: self._hover(None))
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._drag)
        self.cv.bind("<ButtonRelease-1>", self._release)

    # -- areas

    def spot(self, box, click=None, enter=None, leave=None, press=None, drag=None, release=None, cursor="hand2", group="ui", scrolls=False):
        self.spots.append(dict(box=box, click=click, enter=enter, leave=leave, press=press, drag=drag,
                               release=release, cursor=cursor, group=group, scrolls=scrolls))

    def clear(self, group):
        self.cv.delete(group)
        self.spots = [spot for spot in self.spots if spot["group"] != group]
        if self.hot and self.hot["group"] == group:
            self.hot = None
        alive = set(self.cv.find_all())
        self.faders = {item: fader for item, fader in self.faders.items() if item in alive}

    def _find(self, event):
        for spot in reversed(self.spots):
            x0, y0, x1, y1 = spot["box"]
            y = event.y + (self.scroll if spot["scrolls"] else 0)
            if x0 <= event.x < x1 and y0 <= y < y1:
                return spot
        return None

    def _hover(self, spot):
        if spot is self.hot:
            return
        if self.hot and self.hot["leave"]:
            self.hot["leave"]()
        self.hot = spot
        self.cv.configure(cursor=spot["cursor"] if spot else "")
        if spot and spot["enter"]:
            spot["enter"]()

    def _move(self, event):
        self._hover(self._find(event))

    def _press(self, event):
        self.cv.focus_set()
        self.pressed = self._find(event)
        if self.pressed and self.pressed["press"]:
            self.pressed["press"](event)

    def _drag(self, event):
        if self.pressed and self.pressed["drag"]:
            self.pressed["drag"](event)

    def _release(self, event):
        spot, self.pressed = self.pressed, None
        if not spot:
            return
        if spot["release"]:
            spot["release"](event)
        if spot["click"] and self._find(event) is spot:
            spot["click"]()

    # -- drawing

    def image(self, x, y, image, anchor="nw", tags=(), fade=None):
        item = self.cv.create_image(x, y, image=image, anchor=anchor, tags=tags)
        if fade:
            self.faders[item] = fade
        return item

    def text(self, x, y, text, font, fill, anchor="nw", tags=(), **options):
        return self.cv.create_text(x, y, text=text, font=font, fill=fill, anchor=anchor, tags=tags, **options)

    def slide(self, items, dx, dy, seconds=0.42, delay=0.0, ease=ease_out, start_shifted=True, done=None, key=None):
        """Move items by (dx, dy). start_shifted: they begin away from their place and arrive at it."""
        if not self.motion.enabled:
            if not start_shifted:
                for item in items:
                    self.cv.move(item, dx, dy)
            if done:
                done()
            return
        if start_shifted:
            for item in items:
                self.cv.move(item, dx, dy)
        gone = [0.0]

        def step(t):
            change, gone[0] = t - gone[0], t
            sign = -1 if start_shifted else 1
            for item in items:
                self.cv.move(item, sign * dx * change, sign * dy * change)
        self.motion.run(seconds, step, delay, ease, done, key)

    def fade(self, items, seconds=0.42, delay=0.0, out=False, done=None):
        if not self.motion.enabled:
            if done:
                done()
            return
        inks = []
        for item in items:
            kind = self.cv.type(item)
            if kind == "text" or kind == "line":
                inks.append((item, self.cv.itemcget(item, "fill")))
        pictures = [(item, self.faders[item]) for item in items if item in self.faders]

        def step(t):
            shown = 1 - t if out else t
            for item, ink in inks:  # Hidden at zero: paper-coloured text would still show against the artwork.
                self.cv.itemconfigure(item, fill=mix(self.paper, ink, shown), state="normal" if shown > 0.04 else "hidden")
            level = round(shown * 6) / 6
            for item, fader in pictures:
                self.cv.itemconfigure(item, image=fader(level))
        if not out:
            step(0.0)
        self.motion.run(seconds, step, delay, ease_in_out, done)

    def appear(self, items, delay=0.0, dx=0, dy=10, seconds=0.45):
        items = list(items)
        self.fade(items, seconds, delay)
        if dx or dy:
            self.slide(items, dx, dy, seconds, delay)

    # -- scrolling

    def set_reach(self, content_height, colour, keep=False):
        """Call after drawing scrolling content of this height."""
        before, self.scroll = self.scroll, 0.0
        self.reach = max(0.0, content_height - self.height)
        self.thumb_colour = colour
        self.motion.stop((self, "scroll"))
        self.motion.stop((self, "thumb"))
        if self.thumb is not None:
            self.cv.delete(self.thumb)
            self.thumb = None
        self.scroll = clamp(before, 0.0, self.reach) if keep else 0.0
        self.cv.move("content", 0, -self.scroll)

    def scroll_to(self, target):
        target = clamp(target, 0.0, self.reach)
        start = self.scroll

        def step(t):
            position = start + (target - start) * t
            self.cv.move("content", 0, self.scroll - position)
            self.scroll = position
            self._show_thumb()
        self.motion.stop((self, "thumb"))
        self.motion.run(0.26, step, key=(self, "scroll"), done=self._hide_thumb)

    def wheel(self, steps):
        if self.reach > 0:
            start = self.target if self.motion.running((self, "scroll")) else self.scroll
            self.target = clamp(start + steps * 58, 0.0, self.reach)
            self.scroll_to(self.target)

    def _show_thumb(self, alpha=0.8):
        height = self.height
        length = max(26, height * height / (height + self.reach))
        y = (height - length) * (self.scroll / self.reach if self.reach else 0)
        image = self.sprites.panel(4, length, 2, self.thumb_colour, alpha)
        if self.thumb is None or not self.cv.type(self.thumb):
            self.thumb = self.cv.create_image(0, 0, anchor="ne")
        self.cv.itemconfigure(self.thumb, image=image)
        self.cv.coords(self.thumb, self.width - 1, y)
        self.cv.tag_raise(self.thumb)

    def _hide_thumb(self):
        self.motion.run(0.5, lambda t: self._show_thumb(0.8 * (1 - round(t * 5) / 5)), delay=0.7, key=(self, "thumb"),
                        done=lambda: self.thumb is not None and self.cv.delete(self.thumb))


# ---- the living background ---------------------------------------------------------------------

class Scene:
    """Sky, hills, one plant, and drifting lights, repeated at the right offset on every canvas laid over it."""

    LIGHTS = 7

    def __init__(self, app, surface, plant, hill_offset, theme, moon=False):
        self.app, self.sprites, self.motion = app, app.sprites, app.motion
        self.plant, self.hill_offset, self.theme = plant, hill_offset, theme
        self.views, self.size = [], (1, 1)
        self.dark = theme["name"] == "dark"
        self.started = None
        self.grown = not self.motion.enabled
        self.frame = GROW if self.grown else 0
        self.phase = None
        self.paused = lambda: False
        self.pointer = None
        seed = random.Random(hill_offset + 5)
        self.lights = [dict(x=seed.random(), y=seed.random(), a=seed.uniform(0.05, 0.12), b=seed.uniform(0.07, 0.16), p=seed.uniform(0, 6.28),
                            q=seed.uniform(0, 6.28), beat=seed.uniform(0.7, 1.5), size=seed.choice((14, 18, 24)), dx=0.0, dy=0.0) for _ in range(self.LIGHTS)]
        self.stars = [(seed.uniform(0.42, 0.98), seed.uniform(8, 66), seed.uniform(0, 6.28), seed.uniform(0.6, 1.4)) for _ in range(9)] if moon and self.dark else []
        self.has_moon = moon
        self.attach(surface, 0, 0)
        self.motion.ambient.append(self.animate)

    def close(self):
        if self.animate in self.motion.ambient:
            self.motion.ambient.remove(self.animate)

    def settle(self):
        """Motion was switched off: show the grown plant at rest."""
        self.grown, self.started, self.frame = True, None, GROW
        self.place()

    def attach(self, surface, x, y):
        """Paint the same background on `surface`, whose top left corner sits at (x, y) of the window."""
        cv, items = surface.cv, {}
        self.detach(surface)
        name = self.theme["name"]
        items["sky"] = cv.create_image(0, 0, anchor="ne", image=self.sprites.art(f"sky-{name}"), tags="scene")
        items["hills"] = cv.create_image(0, 0, anchor="sw", image=self.sprites.art(f"hills-{name}"), tags="scene")
        items["stars"] = [cv.create_image(0, 0, tags="scene") for _ in self.stars] if (x, y) == (0, 0) else []
        if self.has_moon and (x, y) == (0, 0):
            items["halo"] = cv.create_image(0, 0, tags="scene")
            items["moon"] = cv.create_image(0, 0, tags="scene")
        if self.plant:
            items["plant"] = cv.create_image(0, 0, anchor="ne" if self.plant == "olive" else "se", tags="scene")
        items["lights"] = [cv.create_image(0, 0, tags="scene") for _ in self.lights]
        cv.tag_lower("scene")
        self.views.append((surface, x, y, items))
        self.place()

    def detach(self, surface):
        self.views = [view for view in self.views if view[0] is not surface]

    def resize(self, width, height):
        self.size = (width, height)
        self.place()

    def place(self):
        width, height = self.size
        for surface, x, y, items in self.views:
            cv = surface.cv
            cv.coords(items["sky"], width - x, -y)
            cv.coords(items["hills"], -self.hill_offset - x, height - y + 34)
            if "plant" in items:
                cv.coords(items["plant"], width - x + 4, (-10 if self.plant == "olive" else height) - y)
                cv.itemconfigure(items["plant"], image=self.sprites.frame(f"{self.plant}-{self.theme['name']}", self.frame))
            for item, (sx, sy, _, _) in zip(items["stars"], self.stars):
                cv.coords(item, sx * width, sy)
                cv.itemconfigure(item, image=self.sprites.glow(7, self.theme["star"], 0.6, core=0.16))
            if "moon" in items:
                cv.coords(items["halo"], width - 46, 42)
                cv.coords(items["moon"], width - 46, 42)
        self.draw_moon()
        self.draw_lights(0.0)

    # -- moon

    def set_day(self, day, animate=True):
        target = moon_phase(day)
        if self.phase is None or not animate:
            self.phase = target
            self.draw_moon()
            return
        start = self.phase
        travel = (target - start + 0.5) % 1 - 0.5

        def step(t):
            self.phase = (start + travel * t) % 1
            self.draw_moon()
        self.motion.run(0.7, step, ease=ease_in_out, key=(self, "moon"))

    def draw_moon(self):
        if not self.has_moon or self.phase is None:
            return
        lit = 0.5 - 0.5 * math.cos(2 * math.pi * self.phase)
        for surface, _, _, items in self.views:
            if "moon" in items:
                surface.cv.itemconfigure(items["moon"], image=self.sprites.moon(self.phase, 46, self.theme["moon"], self.theme["moon_shade"], 0.55 if self.dark else 0.35, 0.11 if self.dark else 0.055))
                surface.cv.itemconfigure(items["halo"], image=self.sprites.glow(118, self.theme["moon"], (0.08 + round(0.2 * lit, 1) * 1.1) if self.dark else 0.22))

    # -- everything that never stops

    def draw_lights(self, now):
        width, height = self.size
        for index, light in enumerate(self.lights):
            x = (light["x"] + 0.12 * math.sin(now * light["a"] * 6.28 + light["p"])) * width
            y = (0.12 + 0.84 * light["y"] + 0.10 * math.sin(now * light["b"] * 6.28 + light["q"])) * height
            if self.pointer:  # Fireflies are curious: they lean towards the mouse.
                far = math.hypot(self.pointer[0] - x, self.pointer[1] - y) or 1
                pull = 26 * clamp(1 - far / 190)
                goal = ((self.pointer[0] - x) / far * pull, (self.pointer[1] - y) / far * pull)
            else:
                goal = (0.0, 0.0)
            light["dx"] += (goal[0] - light["dx"]) * 0.12
            light["dy"] += (goal[1] - light["dy"]) * 0.12
            beat = 0.5 + 0.5 * math.sin(now * light["beat"] * 2.2 + light["p"])
            level = round(beat * 6) / 6
            image = self.sprites.glow(light["size"], self.theme["light"], self.theme["light_low"] + (self.theme["light_high"] - self.theme["light_low"]) * level, core=0.14)
            for surface, ox, oy, items in self.views:
                item = items["lights"][index]
                surface.cv.coords(item, x + light["dx"] - ox, y + light["dy"] - oy)
                surface.cv.itemconfigure(item, image=image)

    def animate(self, now):
        if self.paused():
            return
        if self.started is None:
            self.started = now  # Start growing when the window is first painted, not while it is being built.
        age = now - self.started
        if not self.grown:
            self.frame = min(GROW - 1, int(ease_out(clamp(age / 1.6)) * GROW))
            if age >= 1.6:
                self.grown, self.started = True, now
                self.frame = GROW
        else:
            self.frame = GROW + int(age / SWAY_SECONDS * SWAY) % SWAY
        if self.plant:
            image = self.sprites.frame(f"{self.plant}-{self.theme['name']}", self.frame)
            for surface, _, _, items in self.views:
                surface.cv.itemconfigure(items["plant"], image=image)
        for surface, _, _, items in self.views:
            for item, (_, _, offset, speed) in zip(items["stars"], self.stars):
                level = round((0.5 + 0.5 * math.sin(now * speed + offset)) * 5) / 5
                surface.cv.itemconfigure(item, image=self.sprites.glow(7, self.theme["star"], 0.18 + 0.6 * level, core=0.16))
        self.draw_lights(now)

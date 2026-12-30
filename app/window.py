"""The looks: the control window and the boxes over the game. Only drawing, no recognition."""
import ctypes
import math
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

from kinds import KINDS, label

DEEP = "#0d333b"        # window
POOL = "#134550"        # panels
POOL_UP = "#1c5a67"
EDGE = "#4b9aa3"        # edge of the coin
AQUA = "#8ff0f2"        # face of the coin
FOAM = "#effcfa"        # text
MIST = "#93c1c4"        # caption
INK = "#0b2a31"         # drawing on a coin
HONEY = "#ffc53d"
HONEY_EDGE = "#c98a12"
WIDTH, HEIGHT = 728, 496
LEFT = 224              # width of the left side
HERE = Path(__file__).parent


# --- drawing: everything at four times the size and then reduced, for smooth edges
def shape(width, height, draw):
    big = Image.new("RGBA", (int(width) * 4, int(height) * 4), (0, 0, 0, 0))
    draw(ImageDraw.Draw(big))
    return big.resize((int(width), int(height)), Image.LANCZOS)


def pill(width, height, radius, color):
    return shape(width, height, lambda d: d.rounded_rectangle(
        (0, 0, int(width) * 4 - 1, int(height) * 4 - 1), radius * 4, fill=color))


@lru_cache(maxsize=64)
def font(size, bold):
    return ImageFont.truetype(str(HERE / "fonts" / f"Fredoka-{600 if bold else 500}.ttf"), size)


@lru_cache(maxsize=2000)
def words(text, size, color, bold=False):
    """Text as an image, in our own font (which then does not have to be installed in Windows)."""
    f, lines = font(size, bold), text.split("\n")
    step = round(size * 1.3)
    width = max(math.ceil(f.getlength(line)) for line in lines) + 2
    image = Image.new("RGBA", (max(width, 1), step * len(lines)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((1, step * i + step / 2), line, font=f, fill=color, anchor="lm")
    return image


def star(cx, cy, r, points=5, inner=0.45, turn=-90):
    return [(cx + (r if i % 2 == 0 else r * inner) * math.cos(math.radians(turn + 180 / points * i)),
             cy + (r if i % 2 == 0 else r * inner) * math.sin(math.radians(turn + 180 / points * i)))
            for i in range(points * 2)]


def glyph(d, key, s, ink):
    """Our own little drawing per kind, in an area of s by s."""
    def box(x0, y0, x1, y1):
        return x0 * s, y0 * s, x1 * s, y1 * s

    def poly(*points, color=ink):
        d.polygon([(x * s, y * s) for x, y in points], fill=color)

    def line(*points, width=.07, color=ink):
        d.line([(x * s, y * s) for x, y in points], fill=color, width=max(int(width * s), 1), joint="curve")
        for x, y in points:
            r = width * s / 2
            d.ellipse((x * s - r, y * s - r, x * s + r, y * s + r), fill=color)

    def drop(cx, top, bottom, r, color=ink):
        cy = bottom - r
        d.ellipse(box(cx - r, cy - r, cx + r, bottom), fill=color)
        poly((cx, top), (cx - r * .93, cy - r * .32), (cx + r * .93, cy - r * .32), color=color)

    def vial(color):
        d.rounded_rectangle(box(.41, .2, .59, .5), .03 * s, fill=ink)
        d.rounded_rectangle(box(.36, .17, .64, .25), .03 * s, fill=ink)
        d.ellipse(box(.27, .4, .73, .84), fill=ink)
        d.chord(box(.32, .45, .68, .79), 0, 180, fill=color)

    if key == "token_link":
        for x, sx in ((.27, 1), (.73, -1)):
            for y, sy in ((.27, 1), (.73, -1)):
                line((x + sx * .13, y), (x, y), (x, y + sy * .13))
        d.ellipse(box(.41, .41, .59, .59), fill=ink)
    elif key == "baby_love":
        d.ellipse(box(.22, .27, .53, .58), fill=ink)
        d.ellipse(box(.47, .27, .78, .58), fill=ink)
        poly((.245, .5), (.755, .5), (.5, .79))
        poly((.4, .4), (.6, .4), (.7, .55), (.3, .55))
    elif key == "lob":
        d.ellipse(box(.34, .3, .8, .76), fill=ink)
        d.polygon(star(.57 * s, .53 * s, .17 * s, 7, .5), fill="#b7f26b")
        for x, y, long in ((.15, .42, .13), (.11, .55, .17), (.17, .68, .13)):
            line((x, y), (x + long, y), width=.05)
    elif key == "star_treat":
        for a in range(5):
            x, y = .5 + .19 * math.cos(math.radians(72 * a - 90)), .5 + .19 * math.sin(math.radians(72 * a - 90))
            d.ellipse(box(x - .15, y - .15, x + .15, y + .15), fill=ink)
        d.polygon(star(.5 * s, .51 * s, .19 * s), fill="#ffe08a")
    elif key == "star_jelly":
        d.pieslice(box(.22, .24, .78, .9), 180, 360, fill=ink)
        for x in (.22, .36, .5, .64):
            d.ellipse(box(x, .5, x + .14, .7), fill=ink)
        d.polygon(star(.5 * s, .43 * s, .13 * s), fill="#ffe08a")
    elif key == "glue":
        d.rounded_rectangle(box(.31, .42, .69, .82), .07 * s, fill=ink)
        poly((.36, .43), (.64, .43), (.55, .3), (.45, .3))
        poly((.46, .29), (.54, .29), (.5, .15))
        d.rounded_rectangle(box(.37, .54, .63, .7), .03 * s, fill="#ffffff")
    elif key == "gumdrops":
        for x, y in ((.36, .5), (.64, .5), (.5, .27)):
            d.pieslice(box(x - .14, y, x + .14, y + .42), 180, 360, fill=ink)
            d.rounded_rectangle(box(x - .14, y + .19, x + .14, y + .28), .03 * s, fill=ink)
    elif key == "diamond_egg":
        d.ellipse(box(.27, .3, .73, .84), fill=ink)
        d.ellipse(box(.31, .16, .69, .72), fill=ink)
        poly((.5, .33), (.62, .5), (.5, .69), (.38, .5), color="#ffffff")
    elif key == "slot_swapper":
        line((.27, .4), (.7, .4))
        line((.58, .27), (.72, .4), (.58, .53))
        line((.73, .64), (.3, .64))
        line((.42, .51), (.28, .64), (.42, .77))
    elif key == "enzymes":
        for x, y, r in ((.38, .4, .17), (.65, .37, .1), (.6, .64, .16), (.34, .69, .08)):
            d.ellipse(box(x - r, y - r, x + r, y + r), fill=ink)
        d.ellipse(box(.32, .33, .41, .42), fill="#b7f26b")
        d.ellipse(box(.54, .57, .63, .66), fill="#b7f26b")
    elif key == "oil":
        drop(.5, .15, .83, .23)
        d.arc(box(.37, .5, .61, .74), 90, 170, fill="#ffffff", width=max(int(.05 * s), 1))
    elif key == "glitter":
        for x, y, r in ((.43, .55, .28), (.7, .3, .15), (.72, .72, .1)):
            d.polygon(star(x * s, y * s, r * s, 4, .3), fill=ink)
    elif key == "red_extract":
        vial("#ff4d4d")
    elif key == "blue_extract":
        vial("#4c7dff")
    elif key == "stinger":
        poly((.3, .2), (.52, .24), (.8, .8), (.24, .46))
        line((.3, .46), (.52, .25), width=.05, color=AQUA)
    elif key == "other":
        d.arc(box(.34, .2, .66, .52), 170, 430, fill=ink, width=max(int(.1 * s), 1))
        line((.56, .49), (.5, .54), (.5, .61), width=.1)
        d.ellipse(box(.435, .7, .565, .83), fill=ink)
    elif key == "common":
        for x, y in ((.36, .38), (.64, .38), (.5, .63)):
            d.ellipse(box(x - .13, y - .13, x + .13, y + .13), fill=ink)


def coin(size, key=None, face=AQUA, edge=EDGE, ink=INK, thick=.07):
    """Coin lit from the side, with a thick bottom edge like in the game."""
    def draw(d):
        s = int(size) * 4
        t = s * thick
        d.ellipse((t / 2, t, s - t / 2 - 1, s - 1), fill=edge)
        d.ellipse((t / 2, 0, s - t / 2 - 1, s - t - 1), fill=face)
        if key:
            layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            glyph(ImageDraw.Draw(layer), key, s - t, ink)
            d._image.alpha_composite(layer, (int(t / 2), 0))
    return shape(size, size, draw)



class Board:
    """A page of the window: a canvas with our own text and buttons."""

    def __init__(self, root, width, height):
        self.root, self.over, self.images = root, None, {}
        self.scale = max(min(root.winfo_fpixels("1i") / 96, (root.winfo_screenheight() - 90) / height), .75)
        self.c = tk.Canvas(root, width=self.z(width), height=self.z(height), bg=DEEP, highlightthickness=0)

    def z(self, v):
        return int(round(v * self.scale))

    def picture(self, name, image):
        self.images[name] = ImageTk.PhotoImage(image, master=self.root)

    def text(self, x, y, text, size, color, bold=False, anchor="nw", tags=()):
        item = self.c.create_image(self.z(x), self.z(y), anchor=anchor, tags=tags)
        self.images[item] = [None, (self.z(size), color, bold), None]
        self.set_text(item, text)
        return item

    def set_text(self, item, text, color=None):
        kept = self.images[item]
        size, old, bold = kept[1]
        if kept[0] == (text, color or old):
            return
        kept[0], kept[1] = (text, color or old), (size, color or old, bold)
        kept[2] = ImageTk.PhotoImage(words(text, size, color or old, bold), master=self.root)
        self.c.itemconfig(item, image=kept[2])

    def hand(self, tag):
        self.c.tag_bind(tag, "<Enter>", lambda _: self.hover(tag))
        self.c.tag_bind(tag, "<Leave>", lambda _: self.hover(None))

    def button(self, tag, action):
        self.c.tag_bind(tag, "<Button-1>", lambda _: action())
        self.hand(tag)

    def hover(self, tag):
        self.over = tag
        self.c.config(cursor="hand2" if tag else "")
        self.paint()

    def paint(self):
        pass

    def pages(self, active, on_page):
        """The switch between the pages, in the same place on each of them."""
        names = ("Tokens", "Hive", "Honey")
        wide = (LEFT - 20) / len(names)
        self.picture("pages", pill(self.z(LEFT - 20), self.z(34), self.z(17), POOL))
        self.picture("page_on", pill(self.z(wide), self.z(34), self.z(17), HONEY))
        self.c.create_image(self.z(20), self.z(16), image=self.images["pages"], anchor="nw")
        for i, name in enumerate(names):
            x, tag = 20 + i * wide, f"page_{name}"
            if name == active:
                self.c.create_image(self.z(x), self.z(16), image=self.images["page_on"], anchor="nw")
            else:
                self.c.create_rectangle(self.z(x), self.z(16), self.z(x + wide), self.z(50), outline="", fill="", tags=tag)
            self.text(x + wide / 2, 33, name, 14, INK if name == active else FOAM, True, "center", tag)
            if name != active:
                self.button(tag, lambda n=name: on_page(n))


class Panel(Board):
    def __init__(self, root, score, wanted, on_start, on_score, on_kinds, on_page):
        super().__init__(root, WIDTH, HEIGHT)
        self.score, self.wanted = score, set(wanted)
        self.on_start, self.on_score, self.on_kinds = on_start, on_score, on_kinds
        self.running, self.checking, self.last = False, False, None
        self.seen, self.spin, self.note_until = {}, None, 0.0
        self.cells = {}
        root.configure(bg=DEEP)
        root.resizable(False, False)
        self.icon = ImageTk.PhotoImage(coin(64, "token_link", HONEY, HONEY_EDGE), master=root)
        root.iconphoto(True, self.icon)
        self.c.pack()
        self.pages("Tokens", on_page)
        self.build_left()
        self.build_tray()
        self.move_knob()
        self.paint()
        self.dark_title()
        for key, action in (("<space>", on_start), ("<Return>", on_start)):
            root.bind(key, lambda _, act=action: act() if self.c.winfo_ismapped() else None)

    # --- left: the big coin and the slider
    def build_left(self):
        c, z, mid = self.c, self.z, 20 + LEFT / 2 - 10
        self.big = 164
        self.main = c.create_image(z(mid), z(150), tags="main")
        self.state = self.text(mid, 258, "", 17, FOAM, True, "center")
        self.button("main", self.on_start)

        self.text(20, 298, "Strictness", 14, FOAM, True)
        self.value = self.text(LEFT, 298, "", 14, HONEY, True, "ne")
        self.track = (29, LEFT - 9, 337)
        x0, x1, y = self.track
        self.picture("groove", pill(z(x1 - x0 + 8), z(6), z(3), POOL_UP))
        c.create_image(z(x0 - 4), z(y), image=self.images["groove"], anchor="w", tags="slide")
        self.fill = c.create_image(z(x0 - 4), z(y), anchor="w", tags="slide")
        self.picture("knob", coin(z(22), None, FOAM, MIST, thick=.1))
        self.knob = c.create_image(0, z(y), image=self.images["knob"], tags="slide")
        self.text(20, 352, "finds more", 12, MIST)
        self.text(LEFT, 352, "fewer mistakes", 12, MIST, anchor="ne")
        c.create_rectangle(z(12), z(y - 16), z(LEFT + 8), z(y + 16), outline="", fill="", tags="slide")
        for event in ("<Button-1>", "<B1-Motion>"):
            c.tag_bind("slide", event, self.drag)
        self.hand("slide")

        self.facts = self.text(20, 410, "", 12, MIST)

    # --- right: the tray of coins; click = box or no box
    def build_tray(self):
        c, z = self.c, self.z
        x0 = LEFT + 24
        self.picture("tray", pill(z(WIDTH - x0 - 16), z(HEIGHT - 32), z(22), POOL))
        c.create_image(z(x0), z(16), image=self.images["tray"], anchor="nw")
        self.text(x0 + 20, 30, "Draw a box around", 16, FOAM, True)
        self.text(x0 + 20, 53, "Click a coin to switch it on or off.", 12, MIST)
        step, left = 72, x0 + 12 + 36
        count = {}
        for key, (name, group, _) in KINDS.items():
            n = count[group] = count.get(group, -1) + 1
            if group == "drop":
                row, x = 1 + n // 6, left + n % 6 * step
            else:                                                # top row: five coins with space between them
                row, x = 0, x0 + 12 + (n + (0 if group == "bee" else 3) + .5) * 86.4
            y = 118 + row * 104 + (26 if row else 0)
            self.make_cell(key, name, x, y)
        y = 190
        c.create_line(z(x0 + 20), z(y), z(WIDTH - 36), z(y), fill=POOL_UP, width=z(2))
        self.note = self.text(x0 + 20, 446, "", 12, MIST)

    def make_cell(self, key, name, x, y):
        c, z, tag = self.c, self.z, f"kind_{key}"
        lines = name.split(" ") if len(name) > 10 else [name]
        ring = c.create_image(z(x), z(y), tags=tag)
        image = c.create_image(z(x), z(y), tags=tag)
        self.cells[key] = {"ring": ring, "coin": image, "badge": c.create_image(z(x + 19), z(y - 19), tags=tag),
                           "names": {}, "text": c.create_image(z(x), z(y + 30), anchor="n", tags=tag)}
        color = KINDS[key][2]
        for state, tint in (("on", FOAM), ("off", MIST)):
            made = [words(line, z(12), tint) for line in lines]
            both = Image.new("RGBA", (max(m.width for m in made), sum(m.height for m in made) - z(3) * (len(made) - 1)))
            top = 0
            for m in made:
                both.alpha_composite(m, ((both.width - m.width) // 2, top))
                top += m.height - z(3)
            self.picture(f"{key}_name_{state}", both)
        size = z(46)
        self.picture(f"{key}_on", coin(size, key, HONEY if key == "token_link" else AQUA,
                                       HONEY_EDGE if key == "token_link" else EDGE))
        self.picture(f"{key}_off", coin(size, key, "#2c7480", "#235d67", "#12414b"))
        self.picture(f"{key}_ring", shape(z(58), z(58), lambda d: d.ellipse(
            (4, 4, z(58) * 4 - 5, z(58) * 4 - 5), outline=color, width=z(3) * 4)))
        self.button(tag, lambda: self.flip(key))

    def flip(self, key):
        self.wanted ^= {key}
        name = KINDS[key][0]
        self.say(f"{name}: {'box on' if key in self.wanted else 'box off'}.", 3)
        self.on_kinds(set(self.wanted))
        self.paint()

    def say(self, text, seconds):
        self.set_text(self.note, text)
        self.note_until = time.perf_counter() + seconds

    def dark_title(self):
        """Windows title bar in the colour of the window."""
        try:
            self.root.update_idletasks()
            handle = ctypes.windll.user32.GetParent(self.root.winfo_id())
            for key, value in ((20, 1), (35, int(DEEP[5:7] + DEEP[3:5] + DEEP[1:3], 16))):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, key, ctypes.byref(ctypes.c_int(value)), 4)
        except Exception:
            pass

    # --- slider
    def drag(self, event):
        x0, x1, _ = self.track
        part = min(max((event.x / self.scale - x0) / (x1 - x0), 0), 1)
        self.score = round(0.05 + part * 0.94, 2)
        self.on_score(self.score)
        self.move_knob()

    def move_knob(self):
        x0, x1, y = self.track
        x = x0 + (self.score - 0.05) / 0.94 * (x1 - x0)
        self.c.coords(self.knob, self.z(x), self.z(y))
        self.picture("fill", pill(max(self.z(x - x0 + 4), 6), self.z(6), self.z(3), HONEY))
        self.c.itemconfig(self.fill, image=self.images["fill"])
        self.set_text(self.value, f"{self.score:.2f}")

    # --- the big coin
    def big_coin(self):
        """Start button; while searching it shows how many are in view."""
        size, up = self.z(self.big), self.over == "main"
        if self.checking:
            face, edge, text, ink = "#2c7480", "#235d67", "One\nmoment", FOAM
        elif self.running:
            face, edge = ("#b4f7f8" if up else AQUA), EDGE
            text, ink = "Stop" if up else str(sum(self.seen.values())), INK
        else:
            face, edge, text, ink = ("#ffd366" if up else HONEY), HONEY_EDGE, "Start", INK
        key = (size, face, edge, text)
        if self.images.get("big_key") != key:
            image = coin(size, None, face, edge)
            ring = shape(size, size, lambda d: d.ellipse(
                (size * .4, size * .29, size * 3.6, size * 3.43), outline=edge, width=max(size // 22, 2)))
            image.alpha_composite(ring)
            height = .46 if text.isdigit() else .2 if "\n" in text else .27
            parts = [words(line, int(size * height), ink, True) for line in text.split("\n")]
            top = int(size * .465 - sum(p.height for p in parts) / 2)
            for p in parts:
                image.alpha_composite(p, ((size - p.width) // 2, top))
                top += p.height
            self.images["big_key"], self.images["big_image"] = key, image
        image = self.images["big_image"]
        if self.spin is not None:                                # flip over, like the coins in the game
            part = min((time.perf_counter() - self.spin) / .32, 1.0)
            if part >= 1:
                self.spin = None
            else:
                image = image.resize((max(int(size * abs(math.cos(math.pi * part))), 4), size), Image.BILINEAR)
                self.root.after(12, self.big_coin)
        self.images["main"] = ImageTk.PhotoImage(image, master=self.root)
        self.c.itemconfig(self.main, image=self.images["main"])

    # --- status
    def paint(self):
        c = self.c
        self.big_coin()
        for key, cell in self.cells.items():
            on = key in self.wanted
            n = self.seen.get(key, 0) if self.running else 0
            c.itemconfig(cell["coin"], image=self.images[f"{key}_{'on' if on else 'off'}"])
            c.itemconfig(cell["text"], image=self.images[f"{key}_name_{'on' if on else 'off'}"])
            c.itemconfig(cell["ring"], image=self.images[f"{key}_ring"] if n or self.over == f"kind_{key}" else "")
            if n:
                name = f"badge_{n}"
                if name not in self.images:
                    badge = pill(self.z(20), self.z(20), self.z(10), FOAM)
                    number = words(str(n), self.z(13), INK, True)
                    badge.alpha_composite(number, ((badge.width - number.width) // 2,
                                                   (badge.height - number.height) // 2))
                    self.picture(name, badge)
                c.itemconfig(cell["badge"], image=self.images[name])
            else:
                c.itemconfig(cell["badge"], image="")

    def update(self, running, seen, facts, checking=""):
        """seen: how many of each kind are in view right now; checking: what the system check is measuring."""
        if self.note_until and time.perf_counter() > self.note_until:
            self.set_text(self.note, "")
            self.note_until = 0.0
        now = (running, tuple(sorted(seen.items())), facts, checking)
        if now == self.last:
            return
        if self.last and running != self.last[0]:
            self.spin = time.perf_counter()
        self.last = now
        self.running, self.checking, self.seen = running, bool(checking), seen
        total = sum(seen.values())
        self.set_text(self.state, "Checking your system" if checking else "Ready to search" if not running
                      else "coin in view" if total == 1 else "coins in view")
        self.set_text(self.facts, facts)
        self.paint()


# --- the boxes over the game
LABELS = {}


def tag_image(canvas, name, color):
    if (name, color) not in LABELS:
        text = words(name, 15, INK, True)
        image = Image.new("RGB", (text.width + 14, 24), INK)
        ImageDraw.Draw(image).rectangle((2, 2, image.width - 3, 21), fill=color)
        image.paste(text, (7, (24 - text.height) // 2), text)
        LABELS[(name, color)] = ImageTk.PhotoImage(image, master=canvas)
    return LABELS[(name, color)]


def draw_boxes(canvas, boxes):
    """boxes: (number, x, y, width, height, kind). Dark edge, so they stand out on every flower."""
    canvas.delete("all")
    order = sorted(boxes, key=lambda b: b[2])
    for _, x, y, w, h, key in order:                             # all boxes first, then the labels on top
        x0, y0, x1, y1 = int(x - w / 2), int(y - h / 2), int(x + w / 2), int(y + h / 2)
        canvas.create_rectangle(x0, y0, x1, y1, outline=INK, width=7)
        canvas.create_rectangle(x0, y0, x1, y1, outline=label(key)[1], width=3)
    taken = []                                                   # where a label already is
    for _, x, y, w, h, key in order:
        name, color, _ = label(key)
        x0, y0, x1, y1 = int(x - w / 2), int(y - h / 2), int(x + w / 2), int(y + h / 2)
        image = tag_image(canvas, name, color)
        wide, high = image.width(), image.height()
        # above the box, otherwise below, beside or higher, so labels never overlap
        places = [(x0 - 3, y0 - high - 2), (x0 - 3, y1 + 4), (x1 + 5, y0), (x0 - wide - 5, y0),
                  (x0 - 3, y0 - 2 * high - 4), (x0 - 3, y1 + high + 6)]
        free = [(a, b) for a, b in places if b >= 0 and not any(
            a < c + e and c < a + wide and b < d + f and d < b + high for c, d, e, f in taken)]
        a, b = free[0] if free else places[0 if places[0][1] >= 0 else 1]
        taken.append((a, b, wide, high))
        canvas.create_image(a, b, image=image, anchor="nw")

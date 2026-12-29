"""Het uiterlijk: het bedieningsvenster en de vakjes over het spel. Alleen tekenen, geen herkenning."""
import ctypes
import math
import time
import tkinter as tk
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

from soorten import KINDS, LEARNED, label

DEEP = "#0d333b"        # venster
POOL = "#134550"        # vlakken
POOL_UP = "#1c5a67"
EDGE = "#4b9aa3"        # rand van het muntje
AQUA = "#8ff0f2"        # voorkant van het muntje
FOAM = "#effcfa"        # tekst
MIST = "#93c1c4"        # bijschrift
INK = "#0b2a31"         # tekening op een muntje
HONEY = "#ffc53d"
HONEY_EDGE = "#c98a12"
CORAL = "#ff6b4a"
CORAL_EDGE = "#b83f24"
WIDTH, HEIGHT = 728, 500
LEFT = 224              # breedte van de linkerkant
HERE = Path(__file__).parent


# --- tekenen: alles op viervoudige grootte en dan verkleind, zodat randen glad zijn
def shape(width, height, draw):
    big = Image.new("RGBA", (int(width) * 4, int(height) * 4), (0, 0, 0, 0))
    draw(ImageDraw.Draw(big))
    return big.resize((int(width), int(height)), Image.LANCZOS)


def pill(width, height, radius, color):
    return shape(width, height, lambda d: d.rounded_rectangle(
        (0, 0, int(width) * 4 - 1, int(height) * 4 - 1), radius * 4, fill=color))


@lru_cache(maxsize=64)
def font(size, bold):
    return ImageFont.truetype(str(HERE / f"Fredoka-{600 if bold else 500}.ttf"), size)


@lru_cache(maxsize=600)
def words(text, size, color, bold=False):
    """Tekst als plaatje, in het eigen lettertype (hoeft dan niet in Windows te staan)."""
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
    """Eigen tekeningetje per soort, in een vlak van s bij s."""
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
    elif key == "andere":
        d.arc(box(.34, .2, .66, .52), 170, 430, fill=ink, width=max(int(.1 * s), 1))
        line((.56, .49), (.5, .54), (.5, .61), width=.1)
        d.ellipse(box(.435, .7, .565, .83), fill=ink)
    elif key == "gewoon":
        for x, y in ((.36, .38), (.64, .38), (.5, .63)):
            d.ellipse(box(x - .13, y - .13, x + .13, y + .13), fill=ink)


def coin(size, key=None, face=AQUA, edge=EDGE, ink=INK, thick=.07):
    """Muntje van opzij belicht, met een dikke onderrand zoals in het spel."""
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


def empty(size, key):
    """Plek van een muntje dat de app nog niet kent."""
    def draw(d):
        s = int(size) * 4
        for a in range(0, 360, 24):
            d.arc((s * .04, s * .02, s * .96, s * .94), a, a + 13, fill=EDGE, width=int(s * .035))
        layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        glyph(ImageDraw.Draw(layer), key, int(s * .93), EDGE)
        layer.putalpha(layer.getchannel("A").point(lambda a: int(a * .75)))
        d._image.alpha_composite(layer, (int(s * .035), 0))
    return shape(size, size, draw)


class Panel:
    def __init__(self, root, score, wanted, on_start, on_record, on_save, on_view, on_score, on_kinds):
        self.root, self.score, self.wanted = root, score, set(wanted)
        self.on_start, self.on_score, self.on_kinds = on_start, on_score, on_kinds
        self.running, self.recording, self.checking, self.over, self.last = False, False, False, None, None
        self.seen, self.spin, self.note_until = {}, None, 0.0
        self.scale = max(min(root.winfo_fpixels("1i") / 96, (root.winfo_screenheight() - 90) / HEIGHT), .75)
        self.images, self.cells = {}, {}
        z = self.z
        root.configure(bg=DEEP)
        root.resizable(False, False)
        self.icon = ImageTk.PhotoImage(coin(64, "token_link", HONEY, HONEY_EDGE), master=root)
        root.iconphoto(True, self.icon)
        self.c = c = tk.Canvas(root, width=z(WIDTH), height=z(HEIGHT), bg=DEEP, highlightthickness=0)
        c.pack()
        self.in_view, self.saved = False, 0
        self.build_left(on_record, on_save, on_view)
        self.build_tray()
        self.move_knob()
        self.paint()
        self.dark_title()
        for key, action in (("<space>", on_start), ("<Return>", on_start)):
            root.bind(key, lambda _, act=action: act())

    # --- links: het grote muntje, de schuif en de kleine knoppen
    def build_left(self, on_record, on_save, on_view):
        c, z, mid = self.c, self.z, 20 + LEFT / 2 - 10
        self.mid, self.big = mid, 148
        self.main = c.create_image(z(mid), z(98), tags="main")
        self.state = self.text(mid, 194, "", 17, FOAM, True, "center")
        self.button("main", self.on_start)

        self.text(20, 224, "Strengheid", 14, FOAM, True)
        self.value = self.text(LEFT, 224, "", 14, HONEY, True, "ne")
        self.track = (29, LEFT - 9, 261)
        x0, x1, y = self.track
        self.picture("groove", pill(z(x1 - x0 + 8), z(6), z(3), POOL_UP))
        c.create_image(z(x0 - 4), z(y), image=self.images["groove"], anchor="w", tags="slide")
        self.fill = c.create_image(z(x0 - 4), z(y), anchor="w", tags="slide")
        self.picture("knob", coin(z(22), None, FOAM, MIST, thick=.1))
        self.knob = c.create_image(0, z(y), image=self.images["knob"], tags="slide")
        self.text(20, 276, "vindt meer", 12, MIST)
        self.text(LEFT, 276, "minder fouten", 12, MIST, anchor="ne")
        c.create_rectangle(z(12), z(y - 16), z(LEFT + 8), z(y + 16), outline="", fill="", tags="slide")
        for event in ("<Button-1>", "<B1-Motion>"):
            c.tag_bind("slide", event, self.drag)
        self.hand("slide")

        wide = LEFT - 20
        for name, color in (("small", POOL), ("small_up", POOL_UP), ("rec", CORAL), ("rec_up", "#ff8468"),
                            ("view", "#2c7f8c"), ("view_up", "#3893a1")):
            self.picture(name, pill(z(wide), z(36), z(18), color))
        self.record = c.create_image(z(20), z(304), image=self.images["small"], anchor="nw", tags="record")
        self.record_text = self.text(38, 322, "Opnemen", 14, FOAM, True, "w", "record")
        self.record_key = self.text(LEFT - 18, 322, "F9", 13, MIST, anchor="e", tags="record")
        self.save = c.create_image(z(20), z(346), image=self.images["small"], anchor="nw", tags="save")
        self.save_text = self.text(38, 364, "Foto met vakjes", 14, FOAM, True, "w", "save")
        self.text(LEFT - 18, 364, "F8", 13, MIST, anchor="e", tags="save")
        self.button("record", on_record)
        self.button("save", on_save)
        self.view = c.create_image(z(20), z(388), image=self.images["small"], anchor="nw", tags="view")
        self.view_text = self.text(38, 406, "Stilzetten", 14, FOAM, True, "w", "view")
        self.text(LEFT - 18, 406, "F7", 13, MIST, anchor="e", tags="view")
        self.button("view", on_view)
        self.facts = self.text(20, 434, "", 12, MIST)

    # --- rechts: het blad met muntjes; klik = wel of geen vakje
    def build_tray(self):
        c, z = self.c, self.z
        x0 = LEFT + 24
        self.picture("tray", pill(z(WIDTH - x0 - 16), z(HEIGHT - 32), z(22), POOL))
        c.create_image(z(x0), z(16), image=self.images["tray"], anchor="nw")
        self.text(x0 + 20, 30, "Hier komt een vakje om", 16, FOAM, True)
        self.text(x0 + 20, 53, "Klik op een muntje om het aan of uit te zetten.", 12, MIST)
        step, left = 72, x0 + 12 + 36
        count = {}
        for key, (name, group, _) in KINDS.items():
            n = count[group] = count.get(group, -1) + 1
            if group == "drop":
                row, x = 1 + n // 6, left + n % 6 * step
            else:                                                # bovenste rij: vier muntjes met ruimte ertussen
                row, x = 0, x0 + 12 + (n + (0 if group == "bij" else 2) + .5) * 108
            y = 110 + row * 94 + (26 if row else 0)
            self.make_cell(key, name, x, y)
        y = 178
        c.create_line(z(x0 + 20), z(y), z(WIDTH - 36), z(y), fill=POOL_UP, width=z(2))
        self.note = self.text(x0 + 20, 416, "", 12, MIST)
        self.default_note()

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
        if key in LEARNED:
            dim = coin(size, key, "#2c7480", "#235d67", "#12414b")
            self.picture(f"{key}_on", coin(size, key, HONEY if key == "token_link" else AQUA,
                                           HONEY_EDGE if key == "token_link" else EDGE))
            self.picture(f"{key}_off", dim)
        else:
            self.picture(f"{key}_on", empty(size, key))
            self.picture(f"{key}_off", empty(size, key))
        self.picture(f"{key}_ring", shape(z(58), z(58), lambda d: d.ellipse(
            (4, 4, z(58) * 4 - 5, z(58) * 4 - 5), outline=color, width=z(3) * 4)))
        self.button(tag, lambda: self.flip(key))

    def flip(self, key):
        if key not in LEARNED:
            self.say(f"{KINDS[key][0]} ken ik nog niet van plaatje. Zo'n drop krijgt nu\nhet label Onbekende drop.", 6)
            return
        self.wanted ^= {key}
        name = KINDS[key][0]
        self.say(f"{name}: {'wel' if key in self.wanted else 'geen'} vakje.", 3)
        self.on_kinds(set(self.wanted))
        self.paint()

    def say(self, text, seconds):
        self.set_text(self.note, text)
        self.note_until = time.perf_counter() + seconds

    def default_note(self):
        missing = [k for k in KINDS if k not in LEARNED]
        text = "" if not missing else (
            f"De {len(missing)} gestippelde ken ik nog niet van plaatje. Ze krijgen nu\n"
            "het label Onbekende drop." if len(missing) > 1 else
            f"{KINDS[missing[0]][0]} ken ik nog niet van plaatje; die heet nu Onbekende drop.")
        self.set_text(self.note, text)
        self.note_until = 0.0

    # --- hulpjes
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

    def dark_title(self):
        """Titelbalk van Windows in de kleur van het venster."""
        try:
            self.root.update_idletasks()
            handle = ctypes.windll.user32.GetParent(self.root.winfo_id())
            for key, value in ((20, 1), (35, int(DEEP[5:7] + DEEP[3:5] + DEEP[1:3], 16))):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, key, ctypes.byref(ctypes.c_int(value)), 4)
        except Exception:
            pass

    # --- schuif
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
        self.set_text(self.value, f"{self.score:.2f}".replace(".", ","))

    # --- het grote muntje
    def big_coin(self):
        """Startknop; tijdens het zoeken staat er hoeveel er nu in beeld is."""
        size, up = self.z(self.big), self.over == "main"
        if self.checking:
            face, edge, text, ink = "#2c7480", "#235d67", "Even\nmeten", FOAM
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
        if self.spin is not None:                                # omdraaien, zoals de muntjes in het spel
            part = min((time.perf_counter() - self.spin) / .32, 1.0)
            if part >= 1:
                self.spin = None
            else:
                image = image.resize((max(int(size * abs(math.cos(math.pi * part))), 4), size), Image.BILINEAR)
                self.root.after(12, self.big_coin)
        self.images["main"] = ImageTk.PhotoImage(image, master=self.root)
        self.c.itemconfig(self.main, image=self.images["main"])

    # --- stand van zaken
    def paint(self):
        c, up = self.c, lambda tag: "_up" if self.over == tag else ""
        self.big_coin()
        c.itemconfig(self.record, image=self.images[("rec" if self.recording else "small") + up("record")])
        c.itemconfig(self.save, image=self.images["small" + up("save")])
        c.itemconfig(self.view, image=self.images[("view" if self.in_view else "small") + up("view")])
        self.set_text(self.record_key, "F9", FOAM if self.recording else MIST)
        for key, cell in self.cells.items():
            on = key in self.wanted and key in LEARNED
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

    def update(self, running, seconds, seen, saved, facts, checking="", in_view=False):
        """seen: per soort hoeveel er nu in beeld zijn; seconds: hoe lang de opname loopt, of None."""
        if self.note_until and time.perf_counter() > self.note_until:
            self.default_note()
        now = (running, seconds, tuple(sorted(seen.items())), saved, facts, checking, in_view)
        if now == self.last:
            return
        if self.last and running != self.last[0]:
            self.spin = time.perf_counter()
        self.last = now
        self.running, self.recording, self.checking, self.seen = running, seconds is not None, bool(checking), seen
        if saved > self.saved:
            self.say("Foto bewaard in de map schermfotos, naast de app.", 5)
        self.saved = saved
        if in_view != self.in_view:
            self.in_view = in_view
            self.say("Alles staat stil. Maak nu je screenshot of deel je scherm.\nDruk op F7 om verder te gaan."
                     if in_view else "De app zoekt weer verder.", 3600 if in_view else 2)
        total = sum(seen.values())
        self.set_text(self.state, f"Meet {checking}" if checking and len(checking) < 16 else "Meet je systeem"
                      if checking else "Stilgezet" if in_view else ("muntje in beeld" if total == 1 else "muntjes in beeld") if running
                      else "Klaar om te zoeken")
        self.set_text(self.record_text, "Opnemen" if seconds is None
                      else f"Stop opname  {seconds // 60}:{seconds % 60:02d}")
        self.set_text(self.save_text, "Foto met vakjes" if not saved else f"Foto bewaard ({saved})")
        self.set_text(self.view_text, "Weer verder" if in_view else "Stilzetten")
        self.set_text(self.facts, facts)
        self.paint()


# --- de vakjes over het spel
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
    """boxes: (nummer, x, y, breedte, hoogte, soort). Donker randje, zodat ze op elke bloem opvallen."""
    canvas.delete("all")
    order = sorted(boxes, key=lambda b: b[2])
    for _, x, y, w, h, key in order:                             # eerst alle vakjes, dan pas de labels eroverheen
        x0, y0, x1, y1 = int(x - w / 2), int(y - h / 2), int(x + w / 2), int(y + h / 2)
        canvas.create_rectangle(x0, y0, x1, y1, outline=INK, width=7)
        canvas.create_rectangle(x0, y0, x1, y1, outline=label(key)[1], width=3)
    taken = []                                                   # waar al een label staat
    for _, x, y, w, h, key in order:
        name, color, _ = label(key)
        x0, y0, x1, y1 = int(x - w / 2), int(y - h / 2), int(x + w / 2), int(y + h / 2)
        image = tag_image(canvas, name, color)
        wide, high = image.width(), image.height()
        # boven het vakje, en anders eronder, ernaast of hoger, zodat labels nooit over elkaar staan
        places = [(x0 - 3, y0 - high - 2), (x0 - 3, y1 + 4), (x1 + 5, y0), (x0 - wide - 5, y0),
                  (x0 - 3, y0 - 2 * high - 4), (x0 - 3, y1 + high + 6)]
        free = [(a, b) for a, b in places if b >= 0 and not any(
            a < c + e and c < a + wide and b < d + f and d < b + high for c, d, e, f in taken)]
        a, b = free[0] if free else places[0 if places[0][1] >= 0 else 1]
        taken.append((a, b, wide, high))
        canvas.create_image(a, b, image=image, anchor="nw")

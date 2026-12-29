"""The Hive page: fill in your hive, see which combos fit together and which bees to swap. Only drawing and clicks."""
import threading
import tkinter as tk
from collections import Counter
from functools import lru_cache
from tkinter import filedialog

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk

import hive as engine
from hive_steps import Follow, draw_step
from window import (AQUA, DEEP, EDGE, FOAM, HONEY, INK, MIST, POOL, POOL_UP, Board, coin, font, pill,
                    shape, star, words)

CORAL, CORAL_EDGE = "#ff6b4a", "#b83f24"
WIDTH, HEIGHT = 1000, 690
SIDE = 336                                                       # where the tray on the right begins
INNER = WIDTH - SIDE - 16 - 40                                   # width of a card in the tray
RARITY = {"Common": "#d79b57", "Rare": "#e4e5ec", "Epic": "#f5d010", "Legendary": "#4bf6e0", "Mythic": "#c3a6ff",
          "Event": "#a6f06a"}
RINGS = [HONEY, "#ff9ad5", CORAL, "#8ab4ff", "#8be88b", "#ffffff", "#d39bff", "#ff9f5a", "#58d6c4", "#d6e85a"]
VIEWS = {"plan": "Plan", "swaps": "Swaps", "all": "All combos", "cost": "Slot Swappers"}


def ring(x):
    return RINGS[x % len(RINGS)]


def mix(a, b, part):
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#%02x%02x%02x" % tuple(round(p + (q - p) * part) for p, q in zip(a, b))


def six(width, height, inset=0.0, drop=0.0):
    """Corners of a lying hexagon."""
    k = inset * width
    return [((x - .5) * (width - 2 * k) + width / 2, (y - .5) * (height - 2 * k) + height / 2 + drop)
            for x, y in ((.25, 0), (.75, 0), (1, .5), (.75, 1), (.25, 1), (0, .5))]


@lru_cache(maxsize=1500)
def hexagon(width, bee, gifted=False, number=None, dim=False, chosen=False):
    """A bee as a cell of the hive, thick like the coins; number: the combo it belongs to."""
    height = round(width * .866)
    face = RARITY[engine.BEES[bee]]
    face = mix(face, DEEP, .55) if dim else face
    edge = ring(number) if number is not None else FOAM if chosen else mix(face, INK, .45)

    def draw(d):
        w, h = width * 4, height * 4
        d.polygon(six(w, h, 0, 0), fill=edge)
        if number is not None or chosen:
            d.polygon(six(w, h, .06, 0), fill=INK)
            d.polygon(six(w, h, .085, 0), fill=face)
        else:
            d.polygon(six(w, h, .035, -w * .02), fill=face)
        if gifted:
            y = h * (.79 if number is None or width >= 60 else .8)
            d.polygon(star(w / 2, y, w * .11), fill=INK)
            d.polygon(star(w / 2, y, w * .075), fill="#ffffff")

    image = shape(width, height, draw)
    size = max(min(round(width * .19), 15), 8)
    while size > 7 and font(size, True).getlength(bee) > width * .84:
        size -= 1
    name = words(bee, size, mix(FOAM, face, .25) if dim else INK, True)
    middle = height * (.5 if number is not None else .46)
    image.alpha_composite(name, (max((width - name.width) // 2, 0), round(middle - name.height / 2)))
    if number is not None:
        text = words(str(number + 1), max(round(width * .22), 9), INK, True)
        image.alpha_composite(text, ((width - text.width) // 2, round(height * .24 - text.height / 2)))
    return image


@lru_cache(maxsize=200)
def plate(width, height, radius, color):
    return pill(width, height, radius, color)


def wrap(text, size, bold, width):
    """Break text into lines that fit."""
    f, lines = font(size, bold), []
    for part in text.split("\n"):
        line = ""
        for word in part.split(" "):
            longer = f"{line} {word}".strip()
            if line and f.getlength(longer) > width:
                lines.append(line)
                line = word
            else:
                line = longer
        lines.append(line)
    return "\n".join(lines)


class HivePage(Board):
    def __init__(self, root, on_page, capture, hide, glass=None):
        """capture() gives a picture of the screen without our own windows; hide(window) keeps one out of it;
        glass() makes a see-through window over the game: (window, canvas)."""
        super().__init__(root, WIDTH, HEIGHT)
        self.capture, self.hide, self.glass = capture, hide, glass
        self.follow = self.over_game = self.drawn = self.told = None      # while the steps are shown on the hive in the game
        self.number = 0
        self.state = engine.load()
        self.goal, self.downsides, self.want, self.alone = "Everything", False, None, True
        self.view, self.back, self.show, self.cell = "plan", "plan", "now", None
        self.result, self.fresh, self.busy, self.note = None, False, False, ""
        self.pictures, self.before, self.marked = {}, None, None
        self.search, self.field, self.todo = "", None, None
        self.keep, self.hits, self.places = [], {}, {}
        self.pages("Hive", on_page)
        self.build_side()
        self.build_tray()
        self.refresh()
        for keys in ("<Key>", "<space>", "<Return>"):            # the last two are shortcuts on the other page
            root.bind(keys, self.typed, add="+")
        root.bind("<MouseWheel>", lambda e: self.scroll(-e.delta / 120 * 5), add="+")

    # --- left: the hive
    def build_side(self):
        c, z = self.c, self.z
        self.title = self.text(20, 70, "", 16, FOAM, True)
        c.tag_bind("cell", "<Button-1>", lambda e: self.pick(self.under(e)))
        c.tag_bind("cell", "<Button-3>", lambda e: self.gift(self.under(e)))
        c.tag_bind("cell", "<Enter>", lambda _: c.config(cursor="hand2"))
        c.tag_bind("cell", "<Leave>", lambda _: c.config(cursor=""))

        self.text(20, 582, "Slots", 14, FOAM, True)
        self.size_text = self.text(SIDE - 16, 582, "", 14, HONEY, True, "ne")
        self.track = (29, SIDE - 25, 616)
        x0, x1, y = self.track
        self.picture("groove", pill(z(x1 - x0 + 8), z(6), z(3), POOL_UP))
        c.create_image(z(x0 - 4), z(y), image=self.images["groove"], anchor="w", tags="slide")
        self.bar = c.create_image(z(x0 - 4), z(y), anchor="w", tags="slide")
        self.picture("knob", coin(z(22), None, FOAM, MIST, thick=.1))
        self.knob = c.create_image(0, z(y), image=self.images["knob"], tags="slide")
        c.create_rectangle(z(12), z(y - 14), z(SIDE - 8), z(y + 14), outline="", fill="", tags="slide")
        for event in ("<Button-1>", "<B1-Motion>"):
            c.tag_bind("slide", event, self.drag)
        c.tag_bind("slide", "<ButtonRelease-1>", lambda _: engine.save(self.state))
        self.hand("slide")
        wide = (SIDE - 16 - 20 - 8) / 2
        self.push("screen", 20, 638, wide, "Read from screen", self.read_screen)
        self.push("file", 28 + wide, 638, wide, "Open screenshot", self.read_file)

    def push(self, tag, x, y, wide, text, action, color=POOL, ink=FOAM):
        """A round button."""
        for state, tint in (("", color), ("_up", mix(color, "#ffffff", .12))):
            self.picture(tag + state, pill(self.z(wide), self.z(36), self.z(18), tint))
        image = self.c.create_image(self.z(x), self.z(y), image=self.images[tag], anchor="nw", tags=tag)
        self.text(x + wide / 2, y + 18, text, 13, ink, True, "center", tag)
        self.hits[tag] = image
        self.button(tag, action)

    def paint(self):
        for tag, image in self.hits.items():
            self.c.itemconfig(image, image=self.images[tag + ("_up" if self.over == tag else "")])

    def drag(self, event):
        x0, x1, _ = self.track
        part = min(max((event.x / self.scale - x0) / (x1 - x0), 0), 1)
        size = 1 + round(part * (len(engine.CELLS) - 1))
        if size != self.state["size"]:
            self.state["size"] = size
            self.pictures, self.cell = {}, None
            self.changed()

    def under(self, event):
        return min(self.places, key=lambda p: np.hypot(self.places[p][0] - event.x, self.places[p][1] - event.y))

    def draw_hive(self):
        c, z, size = self.c, self.z, self.state["size"]
        best = self.show == "best" and self.result
        rows = (size + 4) // 5
        tall = min((566 - 104) / (rows + .5), 66)
        wide = tall / .866
        left = 20 + (SIDE - 36 - 4 * wide) / 2
        bottom = 104 + tall * (rows + .5) + max(0, (462 - tall * (rows + .5)) / 2)
        c.delete("cell")
        self.places, pixels = {}, z(wide) - z(2)
        self.board = []
        for cell in engine.slots(size):
            if best:
                bee, gifted = self.result["end"][cell]
                number = self.result["layout"].get(cell, (0, 0, None))[2]
                image = hexagon(pixels, bee, gifted, number, number is None)
            else:
                bee, gifted = self.state["hive"][cell]
                image = hexagon(pixels, bee, gifted, None, False, cell == self.cell)
            x = z(left + ((cell[0] - 1) * .75 + .5) * wide)
            y = z(bottom - tall * (cell[1] - .5 + (0 if cell[0] % 2 else .5)))
            self.board.append(ImageTk.PhotoImage(image, master=self.root))
            c.create_image(x, y, image=self.board[-1], tags="cell")
            self.places[cell] = (x, y)
        self.wide = pixels
        self.set_text(self.title, "Best layout" if best else "Your hive")
        self.set_text(self.size_text, str(size))
        x0, x1, y = self.track
        x = x0 + (size - 1) / (len(engine.CELLS) - 1) * (x1 - x0)
        c.coords(self.knob, z(x), z(y))
        self.picture("bar", pill(max(z(x - x0 + 4), 6), z(6), z(3), HONEY))
        c.itemconfig(self.bar, image=self.images["bar"])
        self.draw_switch()

    def draw_switch(self):
        """Now / Best, next to the title; only when there is a plan."""
        c, z = self.c, self.z
        c.delete("switch")
        if not self.result:
            return
        self.picture("switch", pill(z(120), z(28), z(14), POOL))
        self.picture("switch_on", pill(z(60), z(28), z(14), "#2c7f8c"))
        x0 = SIDE - 16 - 120
        c.create_image(z(x0), z(66), image=self.images["switch"], anchor="nw", tags="switch")
        for i, (key, name) in enumerate((("now", "Now"), ("best", "Best"))):
            tag = f"switch_{key}"
            if key == self.show:
                c.create_image(z(x0 + 60 * i), z(66), image=self.images["switch_on"], anchor="nw", tags="switch")
            else:
                c.create_rectangle(z(x0 + 60 * i), z(66), z(x0 + 60 * i + 60), z(94), outline="", fill="",
                                   tags=("switch", tag))
            self.text(x0 + 60 * i + 30, 80, name, 13, FOAM if key == self.show else MIST, True, "center", ("switch", tag))
            self.button(tag, lambda k=key: self.flip(k))

    def flip(self, key):
        self.show = key
        self.draw_hive()

    def mark(self, cells=()):
        """Point out cells on the hive while the mouse is on a swap; otherwise the ones of the step to do now."""
        self.c.delete("mark")
        if not cells and self.view == "swaps" and self.show == "now" and self.current():
            cells = self.current()["cells"]
        for cell in cells:
            x, y = self.places[cell]
            w, h = self.wide, self.wide * .866
            points = [(px + x - w / 2, py + y - h / 2) for px, py in six(w, h, -.03)]
            self.c.create_polygon(points, outline=INK, fill="", width=self.z(7), tags="mark")
            self.c.create_polygon(points, outline="#ffffff", fill="", width=self.z(3), tags="mark")

    # --- changing the hive
    def changed(self):
        """The hive is different: the plan no longer fits."""
        self.stop_showing()
        self.result, self.fresh, self.show = None, False, "now"
        engine.save(self.state)
        self.refresh()

    def pick(self, cell):
        if self.show == "best":
            self.flip("now")
        self.back = self.view if self.view != "pick" else self.back
        self.cell, self.view = cell, "pick"
        self.refresh()

    def gift(self, cell):
        bee, gifted = self.state["hive"][cell]
        self.state["hive"][cell] = (bee, not gifted)
        self.changed()

    def put(self, bee):
        old = self.state["hive"][self.cell]
        if bee != old[0] and self.cell in self.pictures:         # recognised wrong: remember what this one looks like
            self.state["learned"].append([bee, engine.pack(self.pictures[self.cell])])
        self.state["hive"][self.cell] = (bee, old[1])
        self.changed()

    def close_pick(self):
        self.cell, self.view = None, self.back
        self.refresh()

    # --- right: what to do
    def build_tray(self):
        c, z = self.c, self.z
        self.picture("tray", pill(z(WIDTH - SIDE - 16), z(HEIGHT - 32), z(22), POOL))
        c.create_image(z(SIDE), z(16), image=self.images["tray"], anchor="nw")
        self.view_top = 170
        self.sheet = s = tk.Canvas(self.c, bg=POOL, highlightthickness=0, width=z(INNER + 16),
                                   height=z(HEIGHT - 30 - self.view_top), yscrollincrement=z(12))
        c.create_window(z(SIDE + 20), z(self.view_top), window=s, anchor="nw")
        s.bind("<Button-4>", lambda _: self.scroll(-5))
        s.bind("<Button-5>", lambda _: self.scroll(5))
        self.thumb = None
        s.tag_bind("thumb", "<B1-Motion>", self.pull)

    def scroll(self, lines):
        if self.c.winfo_ismapped() and self.flow > self.sheet.winfo_reqheight():
            self.sheet.yview_scroll(int(lines), "units")
            self.move_thumb()

    def pull(self, event):
        high = self.sheet.winfo_reqheight()
        self.sheet.yview_moveto(min(max((event.y - self.z(20)) / high, 0), 1))
        self.move_thumb()

    def move_thumb(self):
        s, high = self.sheet, self.sheet.winfo_reqheight()
        s.delete("thumb")
        if self.flow <= high:
            return
        top, end = s.yview()
        x, y0 = self.z(INNER + 10), s.canvasy(0)
        size = max((end - top) * high, self.z(40))
        start = top / max(1 - (end - top), 1e-6) * (high - size)
        s.create_line(x, y0 + start + 6, x, y0 + start + size - 6, width=self.z(6), fill="#2c7f8c",
                      capstyle="round", tags="thumb")

    def chip(self, board, tag, x, y, text, on, action, color=HONEY, pad=12):
        """Small round choice; returns its width."""
        z = self.z
        label = words(text, z(13), INK if on else FOAM, True)
        wide = label.width + 2 * z(pad)
        image = plate(wide, z(28), z(14), color if on else POOL_UP).copy()
        image.alpha_composite(label, ((wide - label.width) // 2, (z(28) - label.height) // 2))
        self.keep.append(ImageTk.PhotoImage(image, master=self.root))
        board.create_image(x, y, image=self.keep[-1], anchor="nw", tags=("top", tag))
        self.press(board, tag, action)
        return wide

    def press(self, board, tag, action):
        board.tag_bind(tag, "<Button-1>", lambda _: action())
        board.tag_bind(tag, "<Enter>", lambda _: board.config(cursor="hand2"))
        board.tag_bind(tag, "<Leave>", lambda _: board.config(cursor=""))

    def refresh(self):
        """Draw everything again for the current state."""
        c, z = self.c, self.z
        if self.todo:
            self.root.after_cancel(self.todo)
            self.todo = None
        c.delete("top", "mark")
        self.keep, self.field = [], None
        x = z(SIDE + 20)
        letters = sum(font(z(13), True).getlength(name) + 2 for name in engine.GOALS) / self.scale
        gaps = 6 * (len(engine.GOALS) - 1)
        pad = min(12, (INNER - gaps - letters) / 2 / len(engine.GOALS) - .5)                 # the row always fits
        for name in engine.GOALS:
            x += self.chip(c, f"goal_{name}", x, z(32), name, name == self.goal, lambda n=name: self.aim(n), HONEY, pad) + z(6)
        self.big_button()
        x = z(SIDE + 20 + 148)
        self.chip(c, "downs", x, z(80), "Allow combos with a downside", self.downsides, self.toggle_downs, AQUA)
        self.label = c.create_image(x, z(112), anchor="nw", tags="top")
        self.status(self.note)
        x = z(SIDE + 20)
        for key, name in VIEWS.items():
            on = key == self.view
            if key == "swaps" and self.result:
                name += f"  {len(self.result['todo']) - self.result['done']}"
            image = words(name, z(15), FOAM if on else MIST, True)
            self.keep.append(ImageTk.PhotoImage(image, master=self.root))
            c.create_image(x, z(137), image=self.keep[-1], anchor="nw", tags=("top", f"view_{key}"))
            if on:
                c.create_line(x + 3, z(162), x + image.width - 3, z(162), fill=HONEY, width=z(3), capstyle="round",
                              tags="top")
            self.press(c, f"view_{key}", lambda k=key: self.open(k))
            x += image.width + z(24)
        self.draw_hive()
        self.mark()
        self.fill_sheet()

    def big_button(self):
        z = self.z
        face = "#2c7480" if self.busy else HONEY
        text = "Working…" if self.busy else "Optimize"
        image = plate(z(136), z(44), z(22), "#235d67" if self.busy else "#c98a12").copy()
        image.alpha_composite(plate(z(136), z(40), z(20), face))
        label = words(text, z(17), FOAM if self.busy else INK, True)
        image.alpha_composite(label, ((z(136) - label.width) // 2, (z(40) - label.height) // 2))
        self.keep.append(ImageTk.PhotoImage(image, master=self.root))
        self.c.delete("go")
        self.c.create_image(z(SIDE + 20), z(80), image=self.keep[-1], anchor="nw", tags=("top", "go"))
        self.press(self.c, "go", self.optimize)

    def status(self, text):
        self.note = text
        self.keep.append(ImageTk.PhotoImage(words(text or " ", self.z(12), MIST), master=self.root))
        self.c.itemconfig(self.label, image=self.keep[-1])

    def aim(self, goal):
        self.goal = goal
        self.again()

    def toggle_downs(self):
        self.downsides = not self.downsides
        self.again()

    def again(self):
        """Another wish: make a new plan if there was one."""
        if self.result:
            self.optimize()
        else:
            self.refresh()

    def open(self, view):
        self.view, self.cell = view, None
        if view == "swaps":
            self.show = "now"
        self.refresh()

    # --- making the plan
    def optimize(self):
        if self.busy:
            return
        self.stop_showing()
        self.busy = True
        self.note = ""
        wish = dict(hive=dict(self.state["hive"]), size=self.state["size"], goal=self.goal, downsides=self.downsides,
                    ignored=set(self.state["ignored"]), want=self.want, alone=self.alone)
        self.answer = None
        self.refresh()
        threading.Thread(target=self.work, args=(wish,), daemon=True).start()
        self.wait()

    def work(self, wish):
        try:
            self.answer = self.make(**wish)
        except Exception as error:
            print("hive plan failed:", repr(error), flush=True)
            self.answer = {"failed": True}

    @staticmethod
    def make(hive, size, goal, downsides, ignored, want, alone):
        needed, steps, new = [], [], hive
        if want is not None:
            change = engine.change(want, hive, size)
            if not change or not engine.only(want, change[0], size):
                return {"misfit": True}
            new, needed, steps = change
        if want is not None and alone:
            chosen, layout = [want], engine.only(want, new, size)
        else:
            chosen, layout = engine.solve(new, size, goal, downsides, ignored, want)
        groups, end = engine.arrange(layout, new, size)
        return dict(chosen=chosen, layout=layout, groups=groups, end=end, needed=needed, steps=steps, want=want, alone=alone)

    def wait(self):
        if self.answer is None:
            self.root.after(50, self.wait)
            return
        self.busy, answer = False, self.answer
        self.result = None
        if "failed" in answer:
            self.note = "That did not work. See log.txt for what went wrong."
        elif "misfit" in answer:
            self.note = f"{engine.COMBOS[self.want]['name']} does not fit in a hive with {self.state['size']} slots."
        else:
            self.result, self.show = {**answer, "todo": self.steps(answer), "done": 0}, "best"
            if self.view == "swaps":
                self.show = "now"
            n, swaps = len(answer["chosen"]), sum(map(len, answer["groups"]))
            self.note = (("" if n == 1 else f"{n} combos at the same time, ")
                         + ("No swaps needed." if not swaps and n == 1 else "no swaps needed." if not swaps else f"{swaps} swap{'' if swaps == 1 else 's'}."))
            if self.view in ("pick", "all"):
                self.view, self.cell = "plan", None
        self.refresh()

    def choose(self, want, alone):
        self.want, self.alone, self.view = want, alone, "plan"
        self.optimize()

    def ignore(self, name):
        self.state["ignored"] ^= {name}
        engine.save(self.state)
        if self.result and self.view == "plan":
            self.optimize()
        else:
            self.fill_sheet(stay=True)

    # --- the swaps, one at a time
    @staticmethod
    def steps(plan):
        """All steps in order: which cells, what is in them before and after, and what to do."""
        names = lambda *bees: [engine.label(b).replace(" ★", " (gifted)") for b in bees]
        todo = []
        for cell, old, new in plan["steps"]:
            what = f"Make {old[0]} gifted" if old[0] == new[0] else "Replace {} with {}".format(*names(old, new))
            todo.append({"cells": (cell,), "before": {cell: old}, "after": {cell: new}, "what": what,
                         "where": engine.where(cell), "combo": None})
        for x, group in enumerate(plan["groups"]):
            for a, b, one, two in group:
                todo.append({"cells": (a, b), "before": {a: one, b: two}, "after": {a: two, b: one}, "combo": x,
                             "what": "Swap {} with {}".format(*names(one, two)),
                             "where": f"{engine.where(a)}  and  {engine.where(b)}"})
        return todo

    def current(self):
        r = self.result
        return r["todo"][r["done"]] if r and r["done"] < len(r["todo"]) else None

    def step(self, forward=True):
        """A step is done, or was not after all: the hive in the app changes along."""
        r = self.result
        if not r or (not self.current() if forward else not r["done"]):
            return
        if not forward:
            r["done"] -= 1
        self.state["hive"].update(self.current()["after" if forward else "before"])
        if forward:
            r["done"] += 1
        self.pictures, self.before, self.show = {}, None, "now"  # the pictures of the bees no longer belong to their cells
        engine.save(self.state)
        if self.current():
            self.note = f"Step {r['done']} of {len(r['todo'])} done." if r["done"] else ""
            self.tell()
            self.refresh()
        else:
            self.stop_showing()
            self.want, self.note = None, "All steps done. Your hive is up to date."
            self.view = "plan" if self.view == "swaps" else self.view
            self.changed()

    def tell(self):
        """Let the follower know what to look for."""
        if self.follow:
            now = self.current()
            self.follow.hive, self.follow.size = dict(self.state["hive"]), self.state["size"]
            self.number += 1                                     # a new number every time, also after going back
            self.follow.step = (self.number, now["cells"], now["after"])

    def start_showing(self):
        """Point out the steps on the hive in the game."""
        if self.follow or not self.current() or not self.glass:
            return
        self.follow = Follow(self.capture, self.state["learned"])
        self.tell()
        self.over_game, self.drawn, self.told = self.glass(), None, None
        self.follow.start()
        self.watch()
        self.fill_sheet()

    def stop_showing(self):
        if self.follow:
            self.follow.stop()
            self.over_game[0].destroy()
            self.follow = self.over_game = None

    def watch(self):
        """Draws what the follower sees, and goes to the next step when it saw that this one is done."""
        f, now = self.follow, self.current()
        if not f:
            return
        if not now:
            self.stop_showing()
            return
        if f.ready == self.number:
            self.step()
            f, now = self.follow, self.current()
            if not f:
                return
        grid, r = f.grid, self.result
        state = (id(grid), self.number) if grid else None
        if state != self.drawn:
            self.drawn = state
            if grid:
                draw_step(self.over_game[1], grid, now["cells"], now["what"], f"Step {r['done'] + 1} of {len(r['todo'])}", self.scale)
            else:
                self.over_game[1].delete("all")
        if f.doing != self.told:
            self.told = f.doing
            if self.view == "swaps":
                self.fill_sheet(stay=True)
        self.root.after(100, self.watch)

    # --- the sheet under the tabs
    def fill_sheet(self, stay=False):
        s = self.sheet
        top = s.yview()[0] if stay else 0
        s.delete("all")
        self.cards, self.flow = [], 0
        {"plan": self.show_plan, "swaps": self.show_swaps, "all": self.show_all, "cost": self.show_cost,
         "pick": self.show_pick}[self.view]()
        self.end_sheet()
        s.yview_moveto(top)
        self.move_thumb()

    def end_sheet(self):
        self.sheet.config(scrollregion=(0, 0, self.z(INNER + 16), max(self.flow, self.sheet.winfo_reqheight())))

    def line(self, text, size=13, color=MIST, bold=False, gap=8, x=0):
        """Loose text on the sheet."""
        z = self.z
        image = words(wrap(text, z(size), bold, z(INNER - x)), z(size), color, bold)
        self.cards.append(ImageTk.PhotoImage(image, master=self.root))
        self.sheet.create_image(z(x), self.flow, image=self.cards[-1], anchor="nw")
        self.flow += image.height + z(gap)

    def card(self, parts, stripe=None, buttons=(), number=None, hover=None):
        """parts: (text, size, color, bold). buttons: (text, action). number: in a disc on the left."""
        z, pad = self.z, self.z(12)
        left = z(44) if number is not None else z(16)
        made = []
        room = z(INNER) - left - pad
        for text, size, color, bold in parts:
            made.append(words(wrap(text, z(size), bold, room), z(size), color, bold))
        height = sum(m.height for m in made) + z(3) * (len(made) - 1) + z(18) + (z(34) if buttons else 0)
        image = plate(z(INNER), height, z(12), POOL_UP).copy()
        if stripe and number is None:
            image.alpha_composite(plate(z(5), height - z(20), z(2), stripe), (z(6), z(10)))
        if number is not None:
            disc = plate(z(24), z(24), z(12), stripe or MIST).copy()
            text = words(str(number), z(13), INK, True)
            disc.alpha_composite(text, ((z(24) - text.width) // 2, (z(24) - text.height) // 2))
            image.alpha_composite(disc, (z(10), z(10)))
        y = z(9)
        for m in made:
            image.alpha_composite(m, (left, y))
            y += m.height + z(3)
        s, tag = self.sheet, f"card_{len(self.cards)}"
        self.cards.append(ImageTk.PhotoImage(image, master=self.root))
        s.create_image(0, self.flow, image=self.cards[-1], anchor="nw", tags=tag)
        if hover:
            s.tag_bind(tag, "<Enter>", lambda _: self.mark(hover))
            s.tag_bind(tag, "<Leave>", lambda _: self.mark())
        x = left
        for text, action in buttons:
            label = words(text, z(12), FOAM, True)
            knob = plate(label.width + z(20), z(25), z(12), "#2c7f8c").copy()
            knob.alpha_composite(label, (z(10), (z(25) - label.height) // 2))
            tag = f"card_{len(self.cards)}"
            self.cards.append(ImageTk.PhotoImage(knob, master=self.root))
            s.create_image(x, self.flow + height - z(34), image=self.cards[-1], anchor="nw", tags=tag)
            self.press(s, tag, action)
            x += knob.width + z(8)
        self.flow += height + z(8)

    def show_plan(self):
        r = self.result
        if self.want is not None:
            combo = engine.COMBOS[self.want]
            self.card([(f"{'Only' if self.alone else 'Plan with'} {combo['name']}", 15, HONEY, True),
                       (combo["effect"], 13, FOAM, False)], HONEY,
                      [("Choose no combo", lambda: self.choose(None, True))])
        if not r:
            if self.pictures:
                self.offer_memory()
            self.line("In the game, stand in front of your hive and click View Hive. Then click Read from screen here: the "
                      "app counts and names your bees.\n\nClick a cell to change the bee, or right-click it to make it "
                      "gifted. Click Optimize to see which combos fit together.", 14, FOAM)
            self.line("Looking for one combo in particular? Find it under All combos.", 13)
            return
        if r["needed"]:
            needed = [f"{text.replace(' ★', ' (gifted)')}{f' x{n}' if n > 1 else ''}" for text, n in Counter(r["needed"]).items()]
            self.card([("You still need", 14, CORAL, True), (", ".join(needed), 14, FOAM, False),
                       ("Do that first; the steps are under Swaps.", 12, MIST, False)], CORAL)
        if not r["chosen"]:
            self.line("No combo fits with these bees and this goal. All combos shows what you are missing.", 14, FOAM)
        for x, i in enumerate(r["chosen"]):
            if r["alone"] and r["want"] is not None:             # already at the top
                break
            combo = engine.COMBOS[i]
            buttons = [] if i == self.want else [("Only this one", lambda n=i: self.choose(n, True)),
                                                 ("Ignore", lambda n=combo["name"]: self.ignore(n))]
            self.card([(combo["name"], 15, FOAM, True), (combo["effect"], 13, MIST, False)], ring(x), buttons, x + 1)
        if self.state["ignored"]:
            self.line(f"{len(self.state['ignored'])} ignored. You can use them again under All combos.", 12)

    def offer_memory(self):
        buttons = [("All names are right", self.remember)]
        if self.before:
            buttons.append(("Undo reading", self.undo))
        self.card([("Read from a screenshot", 14, FOAM, True),
                   ("Check the names and fix the wrong ones. The app remembers what a corrected bee looks like.",
                    13, MIST, False)], AQUA, buttons)

    def remember(self):
        for cell, picture in self.pictures.items():
            self.state["learned"].append([self.state["hive"][cell][0], engine.pack(picture)])
        self.state["learned"] = self.state["learned"][-300:]
        self.pictures, self.before = {}, None
        engine.save(self.state)
        self.status("Remembered. The next screenshot is compared with these bees too.")
        self.fill_sheet()

    def undo(self):
        self.state["size"], self.state["hive"] = self.before
        self.pictures, self.before = {}, None
        self.changed()

    def show_swaps(self):
        r = self.result
        if not r:
            self.line("Click Optimize first. The swaps appear here, step by step.", 14, FOAM)
            return
        now, many = self.current(), len(r["todo"])
        if not now:
            self.line("Everything is already in place. Nothing to swap.", 14, FOAM)
            return
        if self.glass:
            if not self.follow:
                self.card([("See the steps on your hive in the game", 14, FOAM, True),
                           ("The app points out the bees and goes on by itself when you swapped them.", 12, MIST, False)],
                          AQUA, [("Show on my hive", self.start_showing)])
            else:
                self.card([*{"following": (("I see your hive", 14, FOAM, True),
                                           ("Swap the bees that are pointed out. I go to the next step by myself.", 12, MIST, False)),
                             "other": (("That hive looks different", 14, CORAL, True),
                                       ("It does not match the hive in the app. Is it yours? Then use Read from screen first.",
                                        12, MIST, False))}.get(self.follow.doing, (
                                      ("Looking for your hive…", 14, FOAM, True),
                                      ("In the game, stand in front of your hive and click View Hive.", 12, MIST, False)))],
                          AQUA, [("Stop showing", self.end_showing)])
        self.flow += self.z(4)
        self.line(f"Step {r['done'] + 1} of {many}", 17, HONEY, True, 6)
        self.card([(now["what"], 16, FOAM, True), (now["where"], 13, MIST, False)], HONEY,
                  [("Done, next step", self.step)] + ([("Back", lambda: self.step(False))] if r["done"] else []),
                  hover=now["cells"])
        if r["done"] + 1 < many:
            self.flow += self.z(4)
            self.line("After that", 14, FOAM, True, 6)
        for i in range(r["done"] + 1, many):
            step = r["todo"][i]
            combo = engine.COMBOS[r["chosen"][step["combo"]]]["name"] if step["combo"] is not None else ""
            self.card([(step["what"], 14, FOAM, True), (step["where"], 12, MIST, False)] + (
                [(f"for {combo}", 12, ring(step["combo"]), False)] if combo else []),
                CORAL if step["combo"] is None else ring(step["combo"]), (), i + 1, step["cells"])
        self.line("The hive on the left changes after every step. Rows count from the bottom.", 12)

    def end_showing(self):
        self.stop_showing()
        self.fill_sheet(stay=True)

    def show_all(self):
        self.entry("search", "Search a combo, bee or effect", self.search, INNER)
        find, hive, size = self.search.lower(), self.state["hive"], self.state["size"]
        rows = []
        for i, combo in enumerate(engine.COMBOS):
            bees = " ".join(c[2] for c in combo["cells"])
            if not engine.suits(combo, self.goal) or find not in f"{combo['name']} {combo['effect']} {bees}".lower():
                continue
            rows.append((len(engine.missing(combo, hive, size)), combo["name"], i))
        rows.sort()
        self.line(f"{len(rows)} combos" + ("" if self.goal == "Everything" else f" for {self.goal}")
                  + ", the ones you can make first.", 12, MIST, False, 6)
        self.pour(rows)

    def pour(self, rows):
        """Draw a long list in parts, so the window keeps responding."""
        for short, name, i in rows[:8]:
            combo = engine.COMBOS[i]
            lacking = [engine.label(b).replace(" ★", " (gifted)")
                       for b in engine.missing(combo, self.state["hive"], self.state["size"])]
            state = ("You have these bees", "#8be88b") if not short else (
                f"One bee short: {lacking[0]}", HONEY) if short == 1 else (f"Missing: {', '.join(lacking)}", MIST)
            off = name in self.state["ignored"]
            self.card([(name + ("  (ignored)" if off else ""), 15, MIST if off else FOAM, True),
                       (combo["effect"], 13, MIST, False), (state[0], 12, state[1], True)], None,
                      [("Only this one", lambda n=i: self.choose(n, True)),
                       ("Plan with this", lambda n=i: self.choose(n, False)),
                       ("Use again" if off else "Ignore", lambda n=name: self.ignore(n))])
        self.end_sheet()
        self.move_thumb()
        self.todo = self.root.after(8, lambda: self.pour(rows[8:])) if len(rows) > 8 else None

    def show_cost(self):
        r, costs = self.result, self.state["costs"]
        for key, name in (("own", "Slot Swappers you have"), ("price", "Tickets for your next Slot Swapper"),
                          ("tickets", "Tickets you have"), ("honey", "Honey for your next ticket, such as 2.5M")):
            y = self.flow
            self.flow += self.z(8)
            self.line(name, 14, FOAM, False, 0)
            self.flow = y
            self.entry(key, "0" if key != "honey" else "", costs[key], 130, INNER - 130)
        self.flow += self.z(6)
        if not r:
            self.line("Click Optimize to see how many Slot Swappers you need.", 14, FOAM)
            return
        number = {k: int(engine.amount(costs[k]) or 0) for k in ("own", "price", "tickets")}
        needed = sum(len(step["cells"]) == 2 for step in r["todo"][r["done"]:])
        price = min(max(number["price"], 5), 100)
        bill = engine.cost(needed, number["own"], price, number["tickets"], engine.amount(costs["honey"]))
        if not bill["buy"]:
            text = "You have enough."
        else:
            text = f"Buy {bill['buy']} for {bill['tickets']} tickets. "
            text += ("You have enough tickets." if not bill["short"] else f"You are {bill['short']} tickets short" + (
                f": at least {engine.nice(bill['honey'])} honey." if bill["honey"] else
                ". Fill in the honey price to see what that costs."))
        self.card([(f"{needed} Slot Swapper{'' if needed == 1 else 's'} needed", 17, HONEY, True), (text, 14, FOAM, False)],
                  HONEY)
        self.line("Each Slot Swapper costs 5 tickets more than the last one, up to 100.", 12)

    def show_pick(self):
        z, s = self.z, self.sheet
        bee, gifted = self.state["hive"][self.cell]
        self.line(f"{bee}, {engine.where(self.cell)}", 16, FOAM, True, 4)
        self.line("Choose the right bee, then click the next cell.", 12)
        x = self.chip(s, "pick_gift", 0, self.flow, "Gifted", gifted, lambda: self.gift(self.cell), AQUA)
        self.chip(s, "pick_done", x + z(8), self.flow, "Done", False, self.close_pick)
        self.flow += z(42)
        wide, n = (INNER + 8) / 8, 0
        for name in sorted(engine.BEES, key=lambda b: (list(RARITY).index(engine.BEES[b]), b)):
            self.cards.append(ImageTk.PhotoImage(hexagon(z(wide - 6), name, False, None, False, name == bee), master=self.root))
            tag = f"bee_{name}"
            s.create_image(z(n % 8 * wide), self.flow + n // 8 * z(wide * .866 - 1), image=self.cards[-1], anchor="nw", tags=tag)
            self.press(s, tag, lambda b=name: self.put(b))
            n += 1
        self.flow += (n + 7) // 8 * z(wide * .866 - 1)

    # --- typing
    def entry(self, key, hint, value, wide, x=0):
        """Our own text box: click and type."""
        z, s, tag = self.z, self.sheet, f"entry_{key}"
        on = self.field == key
        image = plate(z(wide), z(34), z(17), HONEY if on else EDGE).copy()
        image.alpha_composite(plate(z(wide) - z(4), z(30), z(15), DEEP), (z(2), z(2)))
        text = words(value or ("" if on else hint) or " ", z(14), FOAM if value else MIST)
        room = z(wide) - z(28)
        if text.width > room:
            text = text.crop((text.width - room, 0, text.width, text.height))
        image.alpha_composite(text, (z(14), (z(34) - text.height) // 2))
        if on:
            caret = z(14) + (text.width if value else 0)
            ImageDraw.Draw(image).line((caret, z(9), caret, z(25)), fill=HONEY, width=max(z(2), 1))
        self.cards.append(ImageTk.PhotoImage(image, master=self.root))
        s.create_image(z(x), self.flow, image=self.cards[-1], anchor="nw", tags=tag)
        self.press(s, tag, lambda: self.focus(key))
        self.flow += z(42)

    def focus(self, key):
        self.field = key
        self.root.focus_force()
        self.fill_sheet(stay=True)

    def typed(self, event):
        if not self.c.winfo_ismapped() or not self.field:
            return
        costs = self.state["costs"]
        value = self.search if self.field == "search" else costs[self.field]
        if event.keysym == "BackSpace":
            value = value[:-1]
        elif event.keysym in ("Return", "Escape", "KP_Enter"):
            self.field = None
        elif event.char and event.char.isprintable() and len(value) < 30:
            value += event.char
        else:
            return
        if self.field == "search":
            self.search = value
        elif self.field:
            costs[self.field] = value
            engine.save(self.state)
        if self.todo:
            self.root.after_cancel(self.todo)
            self.todo = None
        self.fill_sheet(stay=self.field != "search")

    # --- reading the hive from a picture
    def read_screen(self):
        Reader(self, self.capture())

    def read_file(self):
        name = filedialog.askopenfilename(parent=self.root, title="Screenshot of your hive",
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if not name:
            return
        image = cv2.imdecode(np.fromfile(name, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            self.status("That picture could not be opened.")
        else:
            Reader(self, image)

    def take(self, size, hive, pictures, doubts):
        """The result of Reader."""
        self.before = (self.state["size"], dict(self.state["hive"]))
        self.state["size"] = size
        self.state["hive"].update(hive)
        self.pictures, self.want, self.view = pictures, None, "plan"
        self.note = f"Read {size} bees. " + (f"Not sure about {len(doubts)}, check them." if doubts else "Check the names.")
        self.changed()


class Reader:
    """Shows a screenshot with the bees that were found on it. Click = gifted or not. If the hive was not found by itself, the
    player clicks its four corners."""

    STEPS = ("Click the middle of the bottom bee in the left column",
             "Click the middle of the bottom bee in the right column",
             "Click the middle of the top bee in the right column",
             "Click the middle of the top bee in the left column")

    def __init__(self, page, image):
        self.page, self.image, self.size = page, image, 0
        self.points, self.hive, self.seen, self.pictures, self.doubts = [], {}, {}, {}, []
        self.grid, self.job, self.found, self.cut = None, None, None, False
        root = page.root
        self.top = t = tk.Toplevel(root, bg=DEEP)
        t.title("Read your hive")
        t.attributes("-topmost", True)
        z = page.z
        wide, high = root.winfo_screenwidth() * .94, root.winfo_screenheight() * .9 - z(72)
        self.ratio = min(wide / image.shape[1], high / image.shape[0], 1.5)
        w, h = int(image.shape[1] * self.ratio), int(image.shape[0] * self.ratio)
        w0 = max(w, z(1040))
        t.geometry(f"{w0}x{h + z(72)}+{max((root.winfo_screenwidth() - w0) // 2, 0)}+10")
        t.resizable(False, False)
        self.bar = tk.Canvas(t, width=w0, height=z(72), bg=DEEP, highlightthickness=0)
        self.bar.pack()
        self.c = tk.Canvas(t, width=w, height=h, bg=INK, highlightthickness=0, cursor="crosshair")
        self.c.pack()
        method = cv2.INTER_AREA if self.ratio < 1 else cv2.INTER_LINEAR
        self.back = ImageTk.PhotoImage(Image.fromarray(cv2.resize(image, (w, h), interpolation=method)[..., ::-1]), master=t)
        self.c.create_image(0, 0, image=self.back, anchor="nw")
        self.c.bind("<Button-1>", self.click)
        t.bind("<Escape>", lambda _: t.destroy())
        self.keep = []
        page.hide(t)
        t.focus_force()
        self.start(None)

    def say(self, text, more="", ready=False):
        """The bar above the picture: what to do, a smaller second line and the buttons."""
        z, b = self.page.z, self.bar
        b.delete("all")
        self.keep = [ImageTk.PhotoImage(words(text, z(17), FOAM, True), master=self.top)]
        b.create_image(z(20), z(25 if more else 36), image=self.keep[0], anchor="w")
        if more:
            self.keep.append(ImageTk.PhotoImage(words(more, z(12.5), MIST), master=self.top))
            b.create_image(z(20), z(51), image=self.keep[1], anchor="w")
        x = int(b["width"]) - z(16)
        buttons = [("Cancel", self.top.destroy)]
        if ready or self.points:
            buttons.insert(0, ("Click the corners", self.corners))
        if ready:
            buttons = [("Use this hive", self.use), *buttons[:1], buttons[1], ("+", lambda: self.resize(1)),
                       ("−", lambda: self.resize(-1))]
        for name, action in buttons:
            main = name == "Use this hive"
            label = words(name, z(18 if len(name) == 1 else 13), INK if main else FOAM, True)
            image = plate(max(label.width + z(28), z(34)), z(34), z(17), HONEY if main else POOL_UP).copy()
            image.alpha_composite(label, ((image.width - label.width) // 2, (z(34) - label.height) // 2))
            self.keep.append(ImageTk.PhotoImage(image, master=self.top))
            tag = f"b{len(self.keep)}"
            b.create_image(x, z(36), image=self.keep[-1], anchor="e", tags=tag)
            self.page.press(b, tag, action)
            x -= image.width + z(8)

    def corners(self):
        """The player shows where the hive is."""
        self.points, self.hive, self.grid, self.job = [], {}, None, None
        self.c.delete("note")
        self.points = []
        self.say(self.STEPS[0])

    def click(self, event):
        if self.job:
            return
        x, y = event.x / self.ratio, event.y / self.ratio
        if self.grid:                                            # recognised: click = gifted
            cell = self.grid.nearest(x, y, list(self.hive))
            if cell:
                bee, gifted = self.hive[cell]
                self.hive[cell] = (bee, not gifted)
                self.fill()
            return
        n = len(self.points)
        if n == 1 and x - self.points[0][0] < 60 or n == 2 and y - self.points[1][1] > 20 or (
                n == 3 and self.points[2][0] - x < 60):
            self.say("That is not the right corner. " + self.STEPS[n])
            return
        self.points.append((x, y))
        r = self.page.z(6)
        self.c.create_oval(event.x - r, event.y - r, event.x + r, event.y + r, fill=HONEY, outline=INK, width=2, tags="note")
        if len(self.points) < 4:
            self.say(self.STEPS[len(self.points)])
        else:
            self.start(self.points)

    def start(self, points):
        """Find, count and name the bees in the background. points: the clicked corners, or None."""
        self.found = None
        self.say("Looking at your bees…" if points else "Looking for your hive…")
        self.job = threading.Thread(target=self.look, args=(points,), daemon=True)
        self.job.start()
        self.top.after(50, self.wait, self.job)

    def look(self, points):
        job = threading.current_thread()
        try:
            if points:
                grid, size = engine.count_between(self.image, points)
                hive = grid and {"grid": grid, "size": size, "cut": False}
            else:
                hive = engine.find(self.image)
            if hive:                                             # a few cells extra, for the + button
                more = min(hive["size"] + 5, len(engine.CELLS))
                hive["seen"] = dict(engine.read(self.image, hive["grid"], more, self.page.state["learned"]))
            if self.job is job:
                self.found = hive
        except Exception as error:
            print("reading the hive failed:", repr(error), flush=True)

    def wait(self, job):
        if self.job is not job:                                  # started over in the meantime
            return
        if job.is_alive():
            self.top.after(50, self.wait, job)
            return
        self.job = None
        if not self.found:
            again = bool(self.points)
            self.corners()
            self.say(("That did not work. " if again else "I can't find your hive. ") + self.STEPS[0],
                     "Or cancel, stand in front of your hive in the game, click View Hive and try again.")
            return
        self.grid, self.size, self.cut, self.seen = (self.found[k] for k in ("grid", "size", "cut", "seen"))
        self.hive = {}
        self.fill()

    def resize(self, step):
        """The player corrects the count."""
        if self.grid:
            self.size, self.cut = min(max(self.size + step, 1), len(engine.CELLS)), False
            self.fill()

    def fill(self):
        """Put the bees that were seen in the cells, and show them."""
        old, self.hive, self.pictures, self.doubts = self.hive, {}, {}, []
        for cell in engine.slots(self.size):
            seen = self.seen.get(cell)
            good = seen is not None and seen["error"] < 70
            name = seen["bee"] if good else self.page.state["hive"][cell][0]
            star = seen["gifted"] if good else self.page.state["hive"][cell][1]
            self.hive[cell] = (name, old[cell][1] if cell in old else star)
            if seen is not None:
                self.pictures[cell] = seen["picture"]
            if not good or seen["error"] > 50 or seen["lead"] < 6:
                self.doubts.append(cell)
        self.names()
        if self.cut:
            self.say(f"I see {self.size} bees, but the top of your hive is hidden",
                     "Cancel, stand in front of your hive in the game, click View Hive and read again. Or use − and +.", True)
        else:
            stars = sum(star for _, star in self.hive.values())
            self.say(f"I count {self.size} bees, {stars} of them gifted",
                     "Star wrong or missing? Click the bee. Wrong number? Use − and +. Orange names are a guess.", True)

    def names(self):
        """Write the names on the picture; doubtful ones in coral."""
        self.c.delete("note")
        z = self.page.z
        self.labels = []
        for cell, (bee, gifted) in self.hive.items():
            x, y, wide, tall = self.grid.spot(cell)
            size = max(min(int(wide * self.ratio * .15), z(16)), 9)
            text = words(bee, size, INK, True)
            extra = size + 2 if gifted else 0
            color = CORAL if cell in self.doubts else HONEY if gifted else FOAM
            image = plate(text.width + extra + 10, text.height + 2, 6, color).copy()
            image.alpha_composite(text, (5, 1))
            if gifted:
                d = ImageDraw.Draw(image)
                d.polygon(star(text.width + 6 + size / 2, image.height / 2, size * .55), fill=CORAL_EDGE if cell in self.doubts else INK)
            self.labels.append(ImageTk.PhotoImage(image, master=self.top))
            self.c.create_image(x * self.ratio, (y + tall * .3) * self.ratio, image=self.labels[-1], tags="note")

    def use(self):
        self.top.destroy()
        self.page.take(self.size, self.hive, self.pictures, self.doubts)

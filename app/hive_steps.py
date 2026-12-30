"""Swap steps on the hive in the game: follows where it is on the screen and sees when a swap is done.

Follow uses nothing from Windows and no tkinter, so it can be tested on its own. draw_step only draws.
"""
import threading
import time

import numpy as np
from PIL import ImageTk

import hive as engine
from window import AQUA, FOAM, HONEY, INK, pill, words

LOOK = 0.7                                                       # seconds between two looks


def place(found, seen, hive):
    """Which rows of the hive are on the screen? The lowest can be hidden, so compare the bees with the known hive.
    Returns a Grid that fits the known hive, or None if this is another hive."""
    clear = {cell: s["bee"] for cell, s in seen.items() if s["error"] < 60 and s["lead"] > 3}
    best = (0, 0)
    for up in range(engine.ROWS):
        same = sum(hive.get((c, r + up), ("",))[0] == bee for (c, r), bee in clear.items())
        best = max(best, (same, -up))
    if best[0] < max(4, .5 * len(clear)):
        return None
    grid = engine.Grid.__new__(engine.Grid)
    grid.H = found["grid"].H @ np.array([[1, 0, 0], [0, 1, best[1] * .935], [0, 0, 1]], float)
    return grid


def likeness(a, b):
    """1 for the same picture, around 0 for something else."""
    a, b = (p.astype(np.float32) - p.mean() for p in (a, b))
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6))


class Follow:
    """Looks at the screen in the background. The page sets step and hive; grid, doing and ready are for the page to read."""

    def __init__(self, capture, learned):
        self.capture, self.eyes, self.learned = capture, engine.Eyes(learned), learned
        self.hive, self.size, self.step = {}, 0, None            # step: (number, cells, what is there afterwards)
        self.grid, self.doing, self.ready = None, "looking", None    # ready: number of a step that was seen to be done
        self.marks, self.before, self.lost, self.agreed = {}, None, 0, 0
        self.stopped = threading.Event()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self):
        self.stopped.set()

    def run(self):
        while not self.stopped.is_set():
            began = time.monotonic()
            try:
                self.look(self.capture())
            except Exception as error:
                print("following the hive failed:", repr(error), flush=True)
                self.grid = None
            took = time.monotonic() - began
            self.stopped.wait(max(LOOK - took, .1) if self.grid else max(1.5, took))      # searching is heavy: rest in between

    def face(self, image, grid, cell):
        return self.eyes.picture(image, *grid.spot(cell))

    def on_screen(self, image, grid):
        out = []
        for cell in engine.slots(self.size):
            x, y, wide, tall = grid.spot(cell)
            if .5 * wide < x < image.shape[1] - .5 * wide and .5 * tall < y < image.shape[0] - .5 * tall:
                out.append(cell)
        return out

    def look(self, image):
        if self.grid is None:
            self.search(image)
            return
        # still in the same place? a swap or something in front of it changes a few cells, a moved camera all of them
        same = [likeness(self.face(image, self.grid, cell), mark) > .75 for cell, mark in self.marks.items()]
        if sum(same) < .5 * len(same):
            self.lost += 1
            if self.lost > 1:
                self.grid, self.before, self.doing = None, None, "looking"
            return
        self.lost = 0
        self.check(image)

    def search(self, image):
        hive, step = dict(self.hive), self.step
        found = engine.find(image)
        if not found:
            self.doing = "looking"
            return
        seen = dict(engine.read(image, found["grid"], found["size"], self.learned))
        grid = place(found, seen, hive)
        if grid is None:
            self.doing = "other"
            return
        self.marks = {cell: self.face(image, grid, cell) for cell in self.on_screen(image, grid)}
        if not self.marks:
            return
        self.lost, self.agreed, self.before, self.doing, self.grid = 0, 0, None, "following", grid
        if step and step == self.step:
            self.remember(image, step)

    def remember(self, image, step):
        """What the cells of this step look like before the swap."""
        self.agreed = 0
        self.before = (step[0], {c: (self.face(image, self.grid, c), engine.gifted(image, self.grid, c)) for c in step[1]})

    def check(self, image):
        step = self.step
        if not step or self.ready == step[0]:
            return
        if self.before is None or self.before[0] != step[0]:
            self.remember(image, step)
            return
        if any(c not in self.marks for c in step[1]):            # not in view: the player says when it is done
            return
        self.agreed = self.agreed + 1 if self.changed(image, step) else 0
        if self.agreed >= 2:                                     # twice in a row, so nothing that just flew past
            for cell in step[1]:
                self.marks[cell] = self.face(image, self.grid, cell)
            self.ready = step[0]

    def changed(self, image, step):
        _, cells, after = step
        old = self.before[1]
        if len(cells) == 2:
            a, b = cells
            now = {c: self.eyes.look(image, *self.grid.spot(c), known=[("a", old[a][0]), ("b", old[b][0])]) for c in cells}
            if likeness(old[a][0], old[b][0]) > .85:             # the same bee twice: only the star tells them apart
                return old[a][1] != old[b][1] and [engine.gifted(image, self.grid, c) for c in cells] == [old[b][1], old[a][1]]
            return (now[a]["bee"], now[b]["bee"]) == ("b", "a") and all(n["error"] < 45 and n["lead"] > 8 for n in now.values())
        bee, star = after[cells[0]]
        was = self.hive[cells[0]]
        if engine.gifted(image, self.grid, cells[0]) != star:
            return False
        if was[0] == bee:
            return old[cells[0]][1] != star
        now = self.eyes.look(image, *self.grid.spot(cells[0]))
        return now["bee"] == bee and now["error"] < 50 and likeness(old[cells[0]][0], now["picture"]) < .8


# --- drawing
def six(grid, cell, grow=1.0):
    """The outline of a cell on the screen, also when it is seen at an angle."""
    u, v = engine.flat(cell)
    corners = ((-2/3, 0), (-1/3, -.5), (1/3, -.5), (2/3, 0), (1/3, .5), (-1/3, .5))
    return [grid.at(u + a * grow, v + b * .935 * grow) for a, b in corners]


def draw_step(canvas, grid, cells, title, text, scale):
    """The cells of one step with an arrow between them, and what to do above or below them."""
    canvas.delete("all")
    thick = max(round(3 * scale), 3)
    for cell, color in zip(cells, (HONEY, AQUA)):
        points = [round(v) for point in six(grid, cell, .97) for v in point]
        canvas.create_polygon(points, outline=INK, fill="", width=3 * thick)
        canvas.create_polygon(points, outline=color, fill="", width=round(1.5 * thick))
    spots = [grid.spot(c) for c in cells]
    if len(spots) == 2:
        (x0, y0, wide, _), (x1, y1, _, _) = spots
        far = np.hypot(x1 - x0, y1 - y0)
        dx, dy = (x1 - x0) / far, (y1 - y0) / far
        cut, bend = min(.42 * wide, .3 * far), min(.12 * far, .5 * wide)
        line = [x0 + dx * cut, y0 + dy * cut, (x0 + x1) / 2 - dy * bend, (y0 + y1) / 2 + dx * bend, x1 - dx * cut, y1 - dy * cut]
        for color, size in ((INK, 3 * thick), (FOAM, round(1.4 * thick))):
            canvas.create_line(*line, smooth=True, width=size, fill=color, arrow="both", capstyle="round",
                               arrowshape=(4 * thick, 5 * thick, 2 * thick) if color == FOAM else (5 * thick, 6 * thick, 3 * thick))
    # the text: next to the hive would be out of sight for some players, so above the highest cell or below the lowest
    big, small = words(title, round(17 * scale), INK, True), words(text, round(13 * scale), INK)
    pad = round(12 * scale)
    w, h = max(big.width, small.width) + 2 * pad, big.height + small.height + pad
    image = pill(w, h, round(12 * scale), HONEY).copy()
    image.alpha_composite(big, (pad, pad // 2))
    image.alpha_composite(small, (pad, pad // 2 + big.height))
    solid = pill(w, h, 0, INK)                                   # no half see-through edges: Windows cannot show those here
    solid.alpha_composite(image)
    canvas.note = ImageTk.PhotoImage(solid, master=canvas)
    top = min(y - .6 * t for _, y, _, t in spots)
    low = max(y + .6 * t for _, y, _, t in spots)
    x = sum(s[0] for s in spots) / len(spots) - w / 2
    y = top - h - thick if top - h - thick > 0 else low + thick
    x = min(max(x, 4), canvas.winfo_width() - w - 4)
    y = min(max(y, 4), canvas.winfo_height() - h - 4)
    canvas.create_image(round(x), round(y), image=canvas.note, anchor="nw")

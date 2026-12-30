"""Hive combo optimizer: which combos fit in a hive together, and which bees to swap. No drawing, no Windows.

A cell is (column, row): columns 1-5 from left to right, rows from the bottom up. Even columns sit half a cell higher.
A hive is a dict from cell to (bee, gifted).
"""
import base64
import json
import random
import re
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
DATA = json.loads((HERE / "data" / "combos.json").read_text(encoding="utf-8"))
BEES = DATA["bees"]                                             # bee: rarity
COMBOS = DATA["combos"]                                         # name, effect, cells: [column, row, bee, gifted]
COLUMNS, ROWS = 5, 10
CELLS = [(c, r) for r in range(1, ROWS + 1) for c in range(1, COLUMNS + 1)]     # the order in which slots are filled
BIT = {cell: 1 << i for i, cell in enumerate(CELLS)}
GOALS = {"Everything": "", "Pollen": "Pollen", "Capacity": "Capacity", "Blue": "Blue|Bubble", "Red": "Red|Flame",
         "White": "White", "Bombs & lobs": "Bomb|Lob", "Honey": "Honey|Convert"}
DOWNSIDE = re.compile(r"x0\.|-\d+%")
UNITS = {"": 1, "k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12, "qd": 1e15}
FILE = HERE / "hive.json"


def label(bee):
    return bee[0] + (" ★" if bee[1] else "")


def where(cell):
    return f"column {cell[0]}, row {cell[1]}"


def places(combo):
    """Every way to put a combo in the largest hive: lists of (cell, bee, gifted needed)."""
    def height(c, r):
        return 2 * r if c % 2 else 2 * r + 1

    out = []
    for shift in range(-4, 5):
        for lift in range(-2 * ROWS, 2 * ROWS + 1):
            spots = []
            for c, r, bee, gifted in combo["cells"]:
                x, h = c + shift, height(c, r) + lift
                y = h // 2 if x % 2 else (h - 1) // 2
                if (x, y) not in BIT or height(x, y) != h:
                    break
                spots.append(((x, y), bee, gifted))
            else:
                out.append(spots)
    return out


PLACES = [places(c) for c in COMBOS]
MASKS = [np.array([sum(BIT[s[0]] for s in spots) for spots in p], np.int64) for p in PLACES]


def slots(size):
    return CELLS[:size]


def has(bee, needed, gifted):
    return bee[0] == needed and (bee[1] or not gifted)


def missing(combo, hive, size):
    """The bees you lack for a combo, as (bee, gifted)."""
    own = Counter(hive[c][0] for c in slots(size))
    stars = Counter(hive[c][0] for c in slots(size) if hive[c][1])
    need = Counter(c[2] for c in combo["cells"])
    need_stars = Counter(c[2] for c in combo["cells"] if c[3])
    out = []
    for bee in need:
        short = max(need[bee] - own[bee], need_stars[bee] - stars[bee], 0)
        out += [(bee, need_stars[bee] > stars[bee])] * short
    return out


def suits(combo, goal):
    return re.search(GOALS[goal], combo["effect"]) is not None


def solve(hive, size, goal="Everything", downsides=False, ignored=(), want=None, seconds=1.5, stop=lambda: False):
    """Fit as many combos as possible, preferring bees that are already in place.

    Returns (numbers of the combos, {cell: (bee, gifted needed, position in that list)}).
    """
    inside = sum(BIT[c] for c in slots(size))
    options = []
    for i, combo in enumerate(COMBOS):
        if i != want and (not suits(combo, goal) or combo["name"] in ignored
                          or (DOWNSIDE.search(combo["effect"]) and not downsides)):
            continue
        if missing(combo, hive, size):
            continue
        fits = np.nonzero((MASKS[i] & ~np.int64(inside)) == 0)[0]
        if not len(fits):
            continue
        ready = np.array([sum(has(hive[cell], bee, gifted) for cell, bee, gifted in PLACES[i][p]) for p in fits], float)
        cells = sorted(combo["cells"], key=lambda c: -c[3])
        options.append((i, fits, MASKS[i][fits], ready, [(c[2], c[3]) for c in cells]))
    stock = {}
    for cell in slots(size):
        bee, gifted = hive[cell]
        stock.setdefault(bee, [0, 0])[1 if gifted else 0] += 1

    best, best_score = [], -1.0
    noise = np.random.default_rng()
    end = breathe = time.perf_counter()
    end += seconds
    while True:
        left = {bee: list(n) for bee, n in stock.items()}
        used, chosen, score = 0, [], 0.0
        order = sorted(options, key=lambda o: -1 if o[0] == want else random.random() / len(o[4]))
        for i, fits, masks, ready, needs in order:
            taken = []
            for bee, gifted in needs:
                n = left[bee]
                kind = 1 if gifted or not n[0] else 0           # keep gifted bees for the combos that need them
                if not n[kind]:
                    break
                n[kind] -= 1
                taken.append((n, kind))
            else:
                free = (masks & used) == 0
                if free.any():
                    value = np.where(free, ready + noise.random(len(ready)) * (4 if i == want else 0.9), -1)
                    top = int(value.argmax())
                    used |= int(masks[top])
                    chosen.append((i, int(fits[top])))
                    score += 1000 + float(value[top])
                    continue
            for n, kind in taken:                               # does not fit: give the bees back
                n[kind] += 1
        if score > best_score:
            best, best_score = chosen, score
        now = time.perf_counter()
        if now >= end or stop():
            break
        if now - breathe > 0.004:                               # leave room for the boxes over the game
            time.sleep(0.001)
            breathe = time.perf_counter()
    layout = {cell: (bee, gifted, x) for x, (i, p) in enumerate(best) for cell, bee, gifted in PLACES[i][p]}
    return [i for i, _ in best], layout


def arrange(layout, hive, size):
    """Which swaps put every combo in place: (steps per combo, the hive afterwards). A step is (cell, cell, bee, bee).

    Bees outside the combos only move when they have to make room.
    """
    left = Counter(hive[c] for c in slots(size))
    goal = {}
    for cell, (bee, gifted, _) in layout.items():               # bees that can stay where they are
        now = hive[cell]
        if has(now, bee, gifted):
            goal[cell] = now
            left[now] -= 1
    for cell, (bee, gifted, _) in sorted(layout.items(), key=lambda e: -e[1][1]):
        if cell in goal:
            continue
        pick = (bee, True) if gifted or left[(bee, False)] <= 0 else (bee, False)
        if left[pick] <= 0:                                     # the gifted one is in use where a normal one would do
            other = next(c for c in goal if goal[c] == pick and not layout[c][1])
            goal[other] = (bee, False)
            left[(bee, False)] -= 1
        else:
            left[pick] -= 1
        goal[cell] = pick
    now = {c: hive[c] for c in slots(size)}
    groups = [[] for _ in range(1 + max((e[2] for e in layout.values()), default=-1))]
    for cell in sorted(layout, key=lambda c: (layout[c][2], CELLS.index(c))):
        if now[cell] == goal[cell]:
            continue
        others = [c for c in slots(size) if now[c] == goal[cell] and goal.get(c) != now[c]]
        other = next((c for c in others if goal.get(c) == now[cell]), others[0])                # helps both at once
        groups[layout[cell][2]].append((cell, other, now[cell], now[other]))
        now[cell], now[other] = now[other], now[cell]
    return groups, now


def change(want, hive, size):
    """What to replace or make gifted so that a combo becomes possible: (new hive, needed bees, steps)."""
    combo = COMBOS[want]
    new, touched, needed, steps = dict(hive), set(), [], []
    uses = Counter(bee for c in COMBOS for bee in {cell[2] for cell in c["cells"]})
    need = Counter(c[2] for c in combo["cells"])
    stars = Counter(c[2] for c in combo["cells"] if c[3])
    keep = set()
    for bee in need:
        keep |= set(sorted((c for c in slots(size) if hive[c][0] == bee), key=lambda c: -hive[c][1])[:need[bee]])

    def worth(cell):
        bee, gifted = hive[cell]
        return 1000 * gifted + 500 * (BEES[bee] == "Event") + uses[bee]

    for bee in need:
        own = [c for c in slots(size) if hive[c][0] == bee]
        add = max(0, need[bee] - len(own))
        gifts = max(0, stars[bee] - sum(hive[c][1] for c in own))
        for cell in [c for c in own if not hive[c][1]][:max(0, gifts - add)]:
            touched.add(cell)
            new[cell] = (bee, True)
            needed.append(f"make {bee} gifted")
            steps.append((cell, hive[cell], (bee, True)))
        for i in range(add):
            loose = [c for c in slots(size) if c not in touched and c not in keep]
            if not loose:
                return None
            cell = min(loose, key=worth)
            touched.add(cell)
            new[cell] = (bee, i < gifts)
            needed.append(label(new[cell]))
            steps.append((cell, hive[cell], new[cell]))
    return new, needed, steps


def only(want, hive, size):
    """The spot for a single combo that takes the fewest swaps, as a layout; None if it does not fit."""
    inside = set(slots(size))
    fits = [p for p in PLACES[want] if all(s[0] in inside for s in p)]
    if not fits:
        return None
    best = max(fits, key=lambda p: sum(has(hive[cell], bee, gifted) for cell, bee, gifted in p))
    return {cell: (bee, gifted, 0) for cell, bee, gifted in best}


# --- slot swappers
def amount(text):
    """'2.5M' or '2,5 m' as a number, or None."""
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(k|m|b|t|qd)?", str(text).strip().lower())
    return float(m[1].replace(",", ".")) * UNITS[m[2] or ""] if m else None


def nice(value):
    for unit, size in (("Qd", 1e15), ("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if value >= size:
            return f"{value / size:,.2f}".rstrip("0").rstrip(".") + unit
    return f"{value:,.0f}"


def cost(needed, own, price, tickets, honey):
    """What the swaps cost: every slot swapper is 5 tickets more expensive than the last one, up to 100."""
    buy = max(0, needed - own)
    total = sum(min(100, price + 5 * i) for i in range(buy))
    short = max(0, total - tickets)
    return {"buy": buy, "tickets": total, "short": short, "honey": short * honey if honey else None}


# --- recognising bees on a screenshot
class Eyes:
    """Compares the picture in each cell with known bees. learned: extra (bee, base64 picture) from the player."""

    SCALES, STEPS = (0.93, 1.0, 1.07), [i * 0.03 for i in range(-4, 5)]

    def __init__(self, learned=()):
        known = json.loads((HERE / "data" / "bee_looks.json").read_text()) + [list(x) for x in learned]
        self.names = [n for n, _ in known]
        raw = np.stack([np.frombuffer(base64.b64decode(v), np.uint8) for _, v in known])
        self.looks, self.grounds = self.prepare(raw)
        i, j = np.meshgrid(np.arange(20), np.arange(16))
        self.u, self.v = i.ravel()[:, None], j.ravel()[:, None]
        self.sub = np.array([(.25, .25), (.75, .25), (.25, .75), (.75, .75)])

    @staticmethod
    def prepare(raw):
        """Subtract the background colour and make brightness comparable."""
        pixels = raw.reshape(len(raw), 320, 3).astype(np.float32)
        ground = np.sort(pixels, axis=1)[:, 160]
        flat = (pixels - ground[:, None]).reshape(len(raw), -1)
        return flat / (np.linalg.norm(flat, axis=1, keepdims=True) + 200), ground

    def picture(self, image, x, y, wide, tall):
        """20 x 16 colours (red, green, blue) around the face in a cell of this size."""
        px = np.floor(x + (-.23 + .55 * (self.u + self.sub[:, 0]) / 20) * wide)
        py = np.floor(y + (-.26 + .52 * (self.v + self.sub[:, 1]) / 16) * tall)
        px, py = np.clip(px, 0, image.shape[1] - 1).astype(int), np.clip(py, 0, image.shape[0] - 1).astype(int)
        return image[py, px, ::-1].astype(np.float32).mean(1).astype(np.uint8).ravel()

    def look(self, image, x, y, wide, tall, known=None):
        """The best matching bee: name, error, lead over the second bee, picture and offset.
        known: compare only with these (name, picture)."""
        names, looks, grounds = self.names, self.looks, self.grounds
        if known:
            names = [n for n, _ in known]
            looks, grounds = self.prepare(np.stack([p for _, p in known]))
        spots = [(s, u * wide, v * tall) for s in self.SCALES for u in self.STEPS for v in self.STEPS]
        raw = np.stack([self.picture(image, x + u, y + v, wide * s, tall * s) for s, u, v in spots])
        flat, ground = self.prepare(raw)
        error = (1 - flat @ looks.T) * 100 + np.abs(ground[:, None] - grounds[None]).sum(2) / 765 * 40
        best = {}
        for t, name in enumerate(names):
            k = int(error[:, t].argmin())
            if name not in best or error[k, t] < best[name][0]:
                best[name] = (float(error[k, t]), k)
        ranked = sorted(best.items(), key=lambda b: b[1][0])
        name, (score, k) = ranked[0]
        return {"bee": name, "error": score, "lead": ranked[1][1][0] - score, "picture": raw[k], "shift": spots[k][1:]}


U = 24                                                          # pixels per column while searching for the hive
SIDES = ((0, 2), (0, -2), (1, 1), (1, -1), (-1, 1), (-1, -1))   # the six neighbours: columns, half cells up


def edges(image):
    """How strong the edges are in the three directions that a honeycomb has."""
    soft = cv2.GaussianBlur(image, (0, 0), .7).astype(np.float32)
    gx, gy = cv2.Sobel(soft, 5, 1, 0), cv2.Sobel(soft, 5, 0, 1)
    best = (gx * gx + gy * gy).argmax(2)[..., None]
    gx, gy = np.take_along_axis(gx, best, 2)[..., 0], np.take_along_axis(gy, best, 2)[..., 0]
    power = np.hypot(gx, gy)
    power = np.minimum(power / (cv2.blur(power, (U, U)) + 25), 2.5)
    angle = np.degrees(np.arctan2(gy, gx)) % 180
    return np.dstack([power * np.maximum(0, 1 - np.abs((angle - d + 90) % 180 - 90) / 32)
                      for d in (90, 30, 150)]).astype(np.float32)


def outline(ratio):
    """The edges of one cell; ratio: its height compared to the width of a column."""
    w, h, z = int(U * 1.33) + 7, int(U * ratio) + 7, 8
    p = np.float32([(-2/3, 0), (-1/3, -ratio/2), (1/3, -ratio/2), (2/3, 0), (1/3, ratio/2), (-1/3, ratio/2)]) * U
    p = (p + [w / 2, h / 2]) * z
    out = np.zeros((h * z, w * z, 3), np.float32)
    for i in range(6):
        a, b = p[i], p[(i + 1) % 6]
        angle = np.degrees(np.arctan2(b[0] - a[0], a[1] - b[1])) % 180
        k = int(np.argmin([abs((angle - d + 90) % 180 - 90) for d in (90, 30, 150)]))
        side = out[..., k].copy()
        cv2.line(side, tuple(int(v) for v in a), tuple(int(v) for v in b), 1.0, int(2.2 * z))
        out[..., k] = side
    return cv2.resize(cv2.GaussianBlur(out, (0, 0), z * .8), (w, h), interpolation=cv2.INTER_AREA)


def shapes(image, widths, ratios=(.9, 1.0, 1.1)):
    """Search for cells of these sizes; yields (how much it looks like a honeycomb, width, ratio, cells)."""
    looks = {t: outline(t) for t in ratios}
    for wide in widths:
        f = U / wide
        found = edges(cv2.resize(image, None, fx=f, fy=f, interpolation=cv2.INTER_AREA))
        for ratio, look in looks.items():
            if found.shape[0] < 2 * look.shape[0] or found.shape[1] < 3 * look.shape[1]:
                continue
            match = cv2.matchTemplate(found, look, cv2.TM_CCOEFF_NORMED)
            y, x = np.nonzero((match == cv2.dilate(match, np.ones((9, 9)))) & (match > .3))
            cells = np.stack([(x + look.shape[1] / 2) / f, (y + look.shape[0] / 2) / f, match[y, x]], 1)
            cells = cells[np.argsort(-cells[:, 2])[:400]]
            if len(cells) < 6:
                continue
            weight, count = np.zeros(len(cells)), np.zeros(len(cells))
            for c, h in SIDES:
                gap = np.hypot(cells[:, None, 0] + c * wide - cells[None, :, 0],
                               cells[:, None, 1] - h * ratio * wide / 2 - cells[None, :, 1])
                near = gap.argmin(1)
                hit = gap[np.arange(len(cells)), near] < .11 * wide
                weight, count = weight + hit * cells[near, 2], count + hit
            yield float((weight * cells[:, 2] * (count >= 3)).sum()), wide, ratio, cells


def connect(cells, wide, ratio):
    """Link cells that are neighbours; returns {number of the cell: (column, half cells up)}."""
    most = {}
    for start in np.argsort(-cells[:, 2])[:25]:
        got, todo = {int(start): (0, 0)}, [int(start)]
        while todo:
            i = todo.pop(0)
            for c, h in SIDES:
                gap = np.hypot(cells[:, 0] - cells[i, 0] - c * wide, cells[:, 1] - cells[i, 1] + h * ratio * wide / 2)
                j, place = int(gap.argmin()), (got[i][0] + c, got[i][1] + h)
                if gap[j] < .13 * wide and j not in got and place not in got.values():
                    got[j] = place
                    todo.append(j)
        if len(got) > len(most):
            most = got
    return most


UNSEEN = -.01                                                   # just below 0: do not count what nobody can see


def bees_at(image, H, places, size=48):
    """For each place (column, half cells up): above 0 if there is a bee, below 0 if not, UNSEEN if it is off the screen.
    A bee sits in a cell with an outline, has a level number (light with a dark outline) on its left, and a face."""
    c0, h1 = min(c for c, _ in places) - 1, max(h for _, h in places) / 2 + 1
    shape = (int((max(c for c, _ in places) + 1 - c0) * size),
             int((h1 - min(h for _, h in places) / 2 + 1) * .935 * size))
    Q = H @ np.array([[1 / size, 0, c0], [0, -1 / size, h1 * .935], [0, 0, 1]], float)
    how = dict(dsize=shape, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    front = cv2.warpPerspective(image, Q, **how)
    seen = cv2.warpPerspective(np.full(image.shape[:2], 255, np.uint8), Q, **how)
    look, half = outline(.935), U / size
    match = cv2.matchTemplate(edges(cv2.resize(front, None, fx=half, fy=half, interpolation=cv2.INTER_AREA)), look,
                              cv2.TM_CCOEFF_NORMED)
    out = {}
    for c, h in places:
        x, y = (c - c0) * size, (h1 - h / 2) * .935 * size
        part = lambda a, b, u, v: (slice(int(y + u * size), int(y + v * size)), slice(int(x + a * size), int(x + b * size)))
        level, face = part(-.6, -.24, -.19, .19), part(-.2, .36, -.3, .3)
        if seen[level].mean() < 230 or seen[face].mean() < 230:
            out[c, h] = UNSEEN
            continue
        light = front[level].max(2)
        dark = light < 75
        near = cv2.dilate(dark.astype(np.uint8), np.ones((5, 5))) > 0
        number = min(dark.mean() / .15, ((light > 165) & near).mean() / .12)
        lab = cv2.cvtColor(front[face], cv2.COLOR_BGR2LAB).astype(np.float32)
        detail = sum(np.abs(np.diff(lab, axis=a)).sum(2).mean() for a in (0, 1))
        u, v = round(x * half - look.shape[1] / 2), round(y * half - look.shape[0] / 2)
        around = match[max(v - 2, 0):max(v + 3, 0), max(u - 2, 0):max(u + 3, 0)]
        cell = float(around.max()) if around.size else 0.0
        if detail <= 14:
            out[c, h] = -3.0                                    # nothing there: an empty slot or the wall
        elif number > .3:
            out[c, h] = 3.0 if cell > .3 else 1.5 if cell > .17 else -.5
        else:
            out[c, h] = 1.0 if number > .08 and cell > .3 else -.5   # something is in front of it, or it is no hive
    return out


def fit(cells, wide, ratio):
    """Lay a grid over the cells; returns (homography, places that fit), or None. Places: (column, half cells up)."""
    linked = connect(cells, wide, ratio)
    pairs = [(p, cells[i, :2]) for i, p in linked.items()]
    for _ in range(3):                                          # more and more cells take part
        if len(pairs) < 7:
            return None
        H, good = cv2.findHomography(np.float32([(c, h / 2 * .935) for (c, h), _ in pairs]),
                                     np.float32([xy for _, xy in pairs]), cv2.RANSAC, .07 * wide)
        if H is None or good.sum() < 7:
            return None
        inside, pairs = [p for (p, _), g in zip(pairs, good.ravel()) if g], []
        (c0, h0), (c1, h1) = np.min(inside, 0), np.max(inside, 0)
        for c in range(c0 - 2, c1 + 3):
            for h in range(h0 - 4, h1 + 5):
                x, y, z = H @ (c, h / 2 * .935, 1.0)
                if (c + h) % 2 == 0 and z > .2:
                    gap = np.hypot(cells[:, 0] - x / z, cells[:, 1] - y / z)
                    if gap.min() < .1 * wide:
                        pairs.append(((c, h), cells[int(gap.argmin()), :2]))
    return H, inside


def count(image, H, inside):
    """Which part of the grid is the hive, and up to which slot are there bees?"""
    (c0, h0), (c1, h1) = np.min(inside, 0), np.max(inside, 0)
    around = [(c, h) for c in range(c0 - 5, c1 + 6) for h in range(h0 - 8, h1 + 21)
              if (c + h) % 2 == 0 and (H @ (c, h / 2 * .935, 1.0))[2] > .2]
    bees, best = bees_at(image, H, around), (0.0,)
    for left in range(c0 - 4, c1 + 1):                          # which column is the first, which row the lowest?
        for low in range(h0 - 8, h1 + 1):
            if (left + low) % 2:
                continue
            total = 0.0
            for n, (c, r) in enumerate(CELLS, 1):
                total += bees.get((left + c - 1, low + 2 * (r - 1) + (c % 2 == 0)), UNSEEN)
                if total > best[0]:
                    best = (total, n, left, low)
    if best[0] < 12:
        return None
    total, size, left, low = best
    row = CELLS[size - 1][1] + 1                                # is there really nothing in the row above?
    above = [bees.get((left + c - 1, low + 2 * (row - 1) + (c % 2 == 0)), UNSEEN) for c in range(1, 6)]
    grid = Grid.__new__(Grid)
    grid.H = H @ np.array([[1, 0, left], [0, 1, low / 2 * .935], [0, 0, 1]], float)
    return {"grid": grid, "size": size, "sure": total / (3 * size), "total": total,
            "cut": row <= ROWS and sum(v == -3.0 for v in above) < 3}


def count_between(image, points):
    """The same count when the player clicked the four corners: bottom left, bottom right, top right, top left."""
    best = (0.0, None, 0)
    if points[1][1] - points[2][1] < 20:                        # the top bee is also the bottom bee: one row
        tries = [(Grid(points, 5), 5, 9)]
    else:
        tries = [(Grid(points, 5 * rows + more), 5 * rows + more, 5 * rows + (4 if more else 0))
                 for rows in range(2, ROWS + 1) for more in (0, 1) if 5 * rows + more <= len(CELLS)]
    for grid, low, high in tries:
        bees = bees_at(image, grid.H, [(c - 1, 2 * (r - 1) + (c % 2 == 0)) for c, r in CELLS[:high]])
        total = 0.0
        for n, (c, r) in enumerate(CELLS[:high], 1):
            total += bees[c - 1, 2 * (r - 1) + (c % 2 == 0)]
            if n >= low and total > best[0]:
                best = (total, grid, n)
    return best[1:]


def find(image):
    """Look for the hive on a screenshot and count the bees. Returns None, or
    {"grid", "size", "cut": the top is hidden or not on the screen, "sure": how clear it was}."""
    small, large = max(30, image.shape[1] * .017), image.shape[0] * .32
    widths = small * 1.13 ** np.arange(max(int(np.log(large / small) / np.log(1.13)) + 1, 1))
    first = sorted(shapes(image, widths), key=lambda s: -s[0])[:1]
    if not first or first[0][0] < 1.0:
        return None
    _, wide, ratio, _ = first[0]
    tries = first + list(shapes(image, (wide * .94, wide * 1.06), (ratio - .05, ratio, ratio + .05)))
    found = []
    for score, wide, ratio, cells in sorted(tries, key=lambda s: -s[0])[:4]:
        grid = score > 2.0 and fit(cells, wide, ratio)
        hive = grid and count(image, *grid)
        if hive:
            found.append(hive)
    return max(found, key=lambda f: f["total"], default=None)


def gifted(image, grid, cell):
    """The inside wall of a gifted bee's cell is pure yellow. A normal one is dark gold, and yellow faces contain blue."""
    x, y, wide, tall = grid.spot(cell)
    v, u = np.mgrid[int(y - .5 * tall):int(y + .5 * tall) + 1, int(x - .7 * wide):int(x + .7 * wide) + 1]
    seen = (v >= 0) & (u >= 0) & (v < image.shape[0]) & (u < image.shape[1])
    b, g, r = (image[np.clip(v, 0, image.shape[0] - 1), np.clip(u, 0, image.shape[1] - 1), k].astype(int) for k in range(3))
    u, v = (u - x) / wide, (v - y) / tall
    inside = seen & (np.abs(v) < .4) & (np.abs(u * 1.5 + v) < .8) & (np.abs(u * 1.5 - v) < .8)
    pure = (r > 140) & (b * 40 < r) & (np.abs(g - r) * 25 < r)
    return bool((pure & inside).sum() > .005 * max(inside.sum(), 1))


def corners(size):
    """The cells to click on a screenshot: bottom left, bottom right, top right, top left."""
    return [(1, 1), (5, 1), (5, max(size // 5, 1)), (1, max((size + 4) // 5, 1))]


def flat(cell):
    c, r = cell
    return float(c - 1), (r - 1 + (0 if c % 2 else 0.5)) * 0.935


class Grid:
    """Where each cell is on a screenshot, also when the hive is seen at an angle. points: the clicked corners."""

    def __init__(self, points, size):
        if size < 10:                                           # one row: assume it is seen from the front
            (x0, y0), (x1, y1) = points[:2]
            wide, slope = (x1 - x0) / 4, (y1 - y0) / 4
            self.H = np.array([[wide, 0, x0], [slope, -wide, y0], [0, 0, 1]], float)
        else:
            self.H = cv2.getPerspectiveTransform(np.float32([flat(c) for c in corners(size)]), np.float32(points))

    def at(self, u, v):
        x, y, z = self.H @ (u, v, 1.0)
        return x / z, y / z

    def spot(self, cell):
        """(x, y, width of a column, height that belongs to it) of a cell."""
        u, v = flat(cell)
        x, y = self.at(u, v)
        a, b, c, d = self.at(u - .5, v), self.at(u + .5, v), self.at(u, v - .5), self.at(u, v + .5)
        return x, y, abs(b[0] - a[0]), abs(d[1] - c[1])

    def nearest(self, x, y, cells):
        """The cell at a point, or None if it is next to the hive."""
        found = min(cells, key=lambda c: np.hypot(self.spot(c)[0] - x, self.spot(c)[1] - y))
        cx, cy, wide, _ = self.spot(found)
        return found if np.hypot(cx - x, cy - y) < 0.6 * wide else None


def read(image, grid, size, learned=()):
    """Recognise a hive cell by cell; yields (cell, result of Eyes.look), cells that are off the screen are skipped."""
    eyes, spots, shifts = Eyes(learned), {}, []
    for cell in slots(size):
        x, y, wide, tall = grid.spot(cell)
        if .5 * wide < x < image.shape[1] - .5 * wide and .4 * tall < y < image.shape[0] - .4 * tall:
            spots[cell] = x, y, wide, tall
    for (c, r), (x, y, wide, tall) in spots.items():            # the faces lie deeper than the edges of the cells:
        found = eyes.look(image, x, y, wide, tall)              # seen from the side they are all a little off
        if found["error"] < 45 and found["lead"] > 8:
            shifts.append((1.0, c, r, found["shift"][0] / wide, found["shift"][1] / tall))
        time.sleep(0.001)
    table, move = np.array(shifts), lambda c, r: (0.0, 0.0)
    if len(shifts) > 7:
        plan = [np.linalg.lstsq(table[:, :3], table[:, k], rcond=None)[0] for k in (3, 4)]
        move = lambda c, r: tuple(float(np.clip(p @ (1, c, r), -.2, .2)) for p in plan)
    elif shifts:
        middle = np.median(table[:, 3:], axis=0)
        move = lambda c, r: middle
    for cell, (x, y, wide, tall) in spots.items():
        dx, dy = move(*cell)
        found = eyes.look(image, x + dx * wide, y + dy * tall, wide, tall)
        yield cell, {**found, "gifted": gifted(image, grid, cell)}


def pack(picture):
    return base64.b64encode(picture.tobytes()).decode()


def load():
    """The hive as it was last time."""
    state = {"size": 25, "hive": {c: ("Basic", False) for c in CELLS}, "ignored": set(), "learned": [],
             "costs": {"own": "", "price": "5", "tickets": "", "honey": ""}}
    try:
        saved = json.loads(FILE.read_text(encoding="utf-8"))
        state["size"] = min(max(int(saved["size"]), 1), len(CELLS))
        for key, (bee, gifted) in saved["hive"].items():
            cell = tuple(int(v) for v in key.split(","))
            if cell in BIT and bee in BEES:
                state["hive"][cell] = (bee, bool(gifted))
        state["ignored"] = set(saved["ignored"]) & {c["name"] for c in COMBOS}
        state["learned"] = [x for x in saved["learned"] if x[0] in BEES]
        state["costs"].update({k: str(v) for k, v in saved["costs"].items() if k in state["costs"]})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return state


def save(state):
    try:
        FILE.write_text(json.dumps({
            "size": state["size"], "hive": {f"{c},{r}": [b, g] for (c, r), (b, g) in state["hive"].items()},
            "ignored": sorted(state["ignored"]), "learned": state["learned"][-300:], "costs": state["costs"]}),
            encoding="utf-8")
    except OSError:
        pass

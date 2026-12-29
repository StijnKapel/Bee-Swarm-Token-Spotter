"""Keeps boxes on moving tokens by measuring the motion of the whole field.

When you run or turn the camera, the field slides across the screen as a flat plane. That motion
(a homography) can be measured from the flowers in a few ms. Every box moves along with it, even while
a coin is edge-on or the model misses it. The model corrects the position as soon as it is done.
"""
import cv2
import numpy as np

PROOF_SHOW = 1.5    # evidence (roughly: successful searches) needed before a box appears
PROOF_MAX = 12.0    # more evidence does not count; lets a coin survive about 0.4 s of being edge-on
GLIDE = 0.03        # time in seconds for a box to glide to its measured position
LEAD = 0.012        # display delay; the box is drawn this far ahead
MAX_TOKENS = 24
PULL = 0.10         # how strongly a search pulls the box; the field motion does the real work
WINDOW = 0.06       # measure speed over this many seconds
FIT = 0.35          # weight of the local correction (refine)
MEMORY = 2.5        # seconds used to determine the fixed box size (a bit over one spin)
STRANGE_SHOW = 5.0  # a drop with an unknown icon has to prove itself longer
OWN = 0.35          # how quickly the own speed of a lob follows what was measured


def warp(H, x, y):
    a, b, c = H @ (x, y, 1.0)
    return a / c, b / c


class Field:
    """Measures how the field moved between the previous frame and this one."""

    def __init__(self):
        self.previous = None
        self.repeat = False                                     # was this exactly the same frame as before?

    def update(self, frame):
        h, w = frame.shape[:2]
        left, top = int(0.11 * w), int(0.08 * h)                # menus do not move, so leave them out
        part = frame[top:int(0.86 * h), left:]
        shrink = max(h / 360, 1.0)                              # small is enough, and equally fast on every screen
        size = (int(part.shape[1] / shrink), int(part.shape[0] / shrink))
        skip = max(int(shrink / 2), 1)                          # on large screens, skip rows and columns first
        small = cv2.resize(np.ascontiguousarray(part[::skip, ::skip, 1]), size, interpolation=cv2.INTER_AREA)
        previous, self.previous = self.previous, small
        self.repeat = previous is not None and previous.shape == small.shape \
            and cv2.norm(previous, small, cv2.NORM_INF) <= 2
        if self.repeat:
            return None
        if previous is None or previous.shape != small.shape:
            return None
        points = cv2.goodFeaturesToTrack(previous, 250, 0.02, 9)
        if points is None or len(points) < 12:
            return None
        after, found, _ = cv2.calcOpticalFlowPyrLK(previous, small, points, None, winSize=(21, 21), maxLevel=4,
                                                   criteria=(3, 15, 0.03))
        ok = found[:, 0] == 1
        if ok.sum() < 12:
            return None
        H, fit = cv2.findHomography(points[ok], after[ok], cv2.RANSAC, 1.5)
        if H is None or fit.mean() < 0.35:
            return None
        to_small = np.array([[1 / shrink, 0, -left / shrink], [0, 1 / shrink, -top / shrink], [0, 0, 1]])
        return np.linalg.inv(to_small) @ H @ to_small


def pace(t, at, jump):
    """Speed over the last few frames together: the timing of a single frame is not precise enough."""
    last = t["trail"][-1]
    t["trail"] = [p for p in t["trail"] if at - p[0] < WINDOW][-12:] + [(at, last[1] + jump[0], last[2] + jump[1])]
    path = np.array(t["trail"])
    if len(path) < 2:
        return t["speed"]
    when = path[:, 0] - at
    weight = np.exp(when / (0.5 * WINDOW))                      # the newest counts most
    when = when - (weight * when).sum() / weight.sum()
    spread = (weight * when * when).sum()
    if spread < 1e-7:
        return t["speed"]
    return tuple(float((weight * when * path[:, d]).sum() / spread) for d in (1, 2))


def between(row, i):
    """Top of a parabola through three neighbours: where exactly between the pixels is the peak?"""
    if i < 1 or i > len(row) - 2:
        return 0.0
    a, b, c = float(row[i - 1]), float(row[i]), float(row[i + 1])
    bend = a - 2 * b + c
    return 0.5 * (a - c) / bend if bend < -1e-9 else 0.0


def gray(frame, x, y, w, h, extra=0):
    """Reduced grey image around a spot, or None at the edge of the screen."""
    x0, y0 = int(x - w / 2 - extra), int(y - h / 2 - extra)
    x1, y1 = x0 + int(w + 2 * extra), y0 + int(h + 2 * extra)
    if x0 < 0 or y0 < 0 or x1 > frame.shape[1] or y1 > frame.shape[0] or x1 - x0 < 16 or y1 - y0 < 16:
        return None
    return cv2.resize(cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), None, fx=.5, fy=.5,
                      interpolation=cv2.INTER_AREA)


def steady(t, at, measured=None):
    """Fixed size of the square box. A spinning coin keeps looking narrower and wider, but at its widest it is
    always the same size: so take nearly the largest recent size, corrected for zooming."""
    if measured:
        t["sizes"].append((at, measured / t["zoom"]))
        t["sizes"] = [s for s in t["sizes"] if at - s[0] <= MEMORY][-90:]
    goal = float(np.percentile([s for _, s in t["sizes"]], 90)) * t["zoom"]
    if not t["shown"]:
        t["box"] = goal                                         # not visible yet: set it right away
        return
    off = abs(goal - t["box"]) / t["box"]
    t["resize"] = off > (0.01 if t["resize"] else 0.08)         # ignore small differences, ease into large ones
    if t["resize"]:
        t["box"] += 0.12 * (goal - t["box"])


def fly(t, before, passed, part=OWN):
    """The own speed of a lob: what is left after the motion of the field and the speed it already had."""
    t["own"] = tuple(min(max(v + part * (now - was) / passed, -4000), 4000)
                     for v, now, was in zip(t["own"], (t["x"], t["y"]), before))


class Tracker:
    """check(frame, spots) gives a confidence for each (x, y, w, h, group) and, for drops, the chance per kind.

    group is "link" (Token Link), "drop" (light blue coin) or "lob" (a ball that flies by itself); names is the list of
    kinds of the drop model.
    """

    def __init__(self, check, names=()):
        self.check, self.names = check, list(names)
        self.field = Field()
        self.tracks, self.number = [], 0
        self.since_scan = np.eye(3)      # motion since the frame that is being searched
        self.at = self.scan_at = None

    def scan_started(self):
        self.since_scan, self.scan_at = np.eye(3), self.at

    def step(self, frame, at, found=None, sure_from=0.5):
        """New frame (captured at time at); found is the result of a finished search."""
        H = self.field.update(frame)
        if self.field.repeat and self.at is not None and at - self.at < 0.06:
            # the game has not drawn a new frame yet: do not conclude that everything stands still
            if found is not None:
                self.merge(frame, self.at, found, sure_from)
                self.one_per_coin()
            return self.tracks
        passed = min(at - self.at, 0.1) if self.at is not None else 0.0
        self.at = at
        moved = H is not None
        if moved:
            self.since_scan = H @ self.since_scan
        for t in self.tracks:
            if moved:
                x, y = warp(H, t["x"], t["y"])
                # the field is tilted: only its width grows at the same rate as the coin
                left, right = warp(H, t["x"] - 60, t["y"]), warp(H, t["x"] + 60, t["y"])
                t["zoom"] *= min(max(np.hypot(right[0] - left[0], right[1] - left[1]) / 120, 0.9), 1.1)
                jump = (x - t["x"], y - t["y"])
                t["x"], t["y"] = x, y
            else:
                jump = (0.0, 0.0)
            if t["group"] == "lob":                             # flies on top of the motion of the field
                own = (t["own"][0] * passed, t["own"][1] * passed)
                t["x"], t["y"], jump = t["x"] + own[0], t["y"] + own[1], (jump[0] + own[0], jump[1] + own[1])
            t["speed"] = pace(t, at, jump)
            before = t["x"], t["y"]
            self.refine(frame, t, at)
            if t["group"] == "lob" and passed > 1e-3:
                fly(t, before, passed)
            steady(t, at)

        if found is not None:
            self.merge(frame, at, found, sure_from)
        # look at the spot itself between two searches, so a box does not have to wait on a slow PC
        self.look_again(frame, at, [t for t in self.tracks if at - t["scored"] >= 0.03], sure_from)
        self.tracks = [t for t in self.tracks if t["proof"] > 0 and self.inside(frame, t)]
        self.one_per_coin()
        return self.tracks

    def one_per_coin(self):
        """If one model sees a Token Link and the other a drop in the same place, the most certain one wins."""
        ranked = sorted(self.tracks, key=lambda t: -t["trust"])
        for i, t in enumerate(ranked):
            t["double"] = any(not o["double"] and np.hypot(o["x"] - t["x"], o["y"] - t["y"])
                              < 0.5 * max(t["w"], t["h"], o["w"], o["h"]) for o in ranked[:i])

    @staticmethod
    def inside(frame, t):
        h, w = frame.shape[:2]
        if h <= 600:
            return 0 <= t["x"] < w and 0 <= t["y"] < h
        return 0.10 * w <= t["x"] < w and 0.07 * h <= t["y"] < 0.89 * h     # not over the menus and the taskbar

    def refine(self, frame, t, at):
        """Remove the small remainder: the coin floats above the field and so moves slightly differently."""
        reach = 14
        area = gray(frame, t["x"], t["y"], t["w"], t["h"], reach)
        look = t["look"]
        if area is None or look is None or area.shape[0] < look.shape[0] or area.shape[1] < look.shape[1]:
            t["look"] = gray(frame, t["x"], t["y"], t["w"], t["h"])
            return
        match = cv2.matchTemplate(area, look, cv2.TM_CCOEFF_NORMED)
        _, value, _, (px, py) = cv2.minMaxLoc(match)
        px, py = px + between(match[py], px), py + between(match[:, px], py)    # accurate to a fraction of a pixel
        t["alike"] = value >= 0.55                              # if not: picked up, or something in front of it
        if not t["alike"]:
            return
        t["x"] += FIT * (px * 2 - (area.shape[1] - look.shape[1]))
        t["y"] += FIT * (py * 2 - (area.shape[0] - look.shape[0]))
        t["look"] = gray(frame, t["x"], t["y"], t["w"], t["h"])

    def merge(self, frame, at, found, sure_from):
        """The result belongs to an older frame: first move it along with what the field did since."""
        free = list(self.tracks)
        for score, x, y, w, h, group, chances in sorted(found, key=lambda f: -f[0]):
            x, y = warp(self.since_scan, x, y)
            old = min(max(at - self.scan_at, 0.0), 0.2) if self.scan_at is not None else 0.0
            here = lambda t: (x + t["own"][0] * old, y + t["own"][1] * old)     # a lob flew on since that frame
            near = min((t for t in free if t["group"] == group),
                       key=lambda t: np.hypot(t["x"] - here(t)[0], t["y"] - here(t)[1]), default=None)
            reach = 0.6 if group != "lob" else 1.5 if near and not near["flown"] else 0.9
            if near and np.hypot(near["x"] - here(near)[0], near["y"] - here(near)[1]) < reach * max(w, h, near["w"], near["h"]):
                free.remove(near)
                x, y = here(near)
                off = np.hypot(near["x"] - x, near["y"] - y)
                part = min(max(PULL, (off - 12) / 25), 1.0)      # dampen small jumps of the model
                if group == "lob":
                    part = max(part, 0.5)
                    fly(near, (2 * near["x"] - x, 2 * near["y"] - y), max(at - near["met"], 0.02), 0.5 if near["flown"] else 1.0)
                    near["met"], near["flown"] = at, True
                near["x"] += part * (x - near["x"])
                near["y"] += part * (y - near["y"])
                near["w"] += 0.3 * (w - near["w"])
                near["h"] += 0.3 * (h - near["h"])
                steady(near, at, max(w, h))
                near["look"] = gray(frame, near["x"], near["y"], near["w"], near["h"])
                self.weigh(near, score, chances, at, sure_from)
            elif score >= sure_from and len(self.tracks) < MAX_TOKENS and not any(
                    np.hypot(t["x"] - x, t["y"] - y) < 0.6 * max(w, h) for t in self.tracks):
                self.number += 1
                self.tracks.append({"id": self.number, "x": x, "y": y, "w": w, "h": h, "speed": (0.0, 0.0), "trail": [(at, 0.0, 0.0)],
                                    "proof": 1.0, "scored": at, "shown": False, "alike": True,
                                    "look": gray(frame, x, y, w, h), "group": group, "votes": chances,
                                    "trust": 0.0, "double": False,
                                    "own": (0.0, 0.0), "met": at, "flown": False,
                                    "zoom": 1.0, "sizes": [(at, max(w, h))], "box": max(w, h), "resize": False})
        # what the search did not see: look again at that spot
        self.look_again(frame, at, free, sure_from)

    def look_again(self, frame, at, tracks, sure_from):
        spots = [(t["x"], t["y"], t["w"], t["h"], t["group"]) for t in tracks]
        for t, (score, chances) in zip(tracks, self.check(frame, spots) if spots else []):
            self.weigh(t, score, chances, at, sure_from)

    def weigh(self, t, score, chances, at, sure_from):
        """Add up evidence: a coin that was recognised every time may be edge-on for a moment, a fluke may not."""
        step = min(max((at - t["scored"]) * 30, 0.3), 3.0)      # same weight for slow and fast searching
        t["scored"] = at
        t["trust"] = 0.9 * t["trust"] + 0.1 * score
        if score >= sure_from:
            t["proof"] = min(t["proof"] + step, PROOF_MAX)
        else:
            t["proof"] -= step if t["alike"] else 3 * step
        if chances is not None and score >= sure_from:
            t["votes"] = 0.85 * t["votes"] + score * chances    # the name is the average of many looks
        enough = STRANGE_SHOW if self.key(t) == "other" else PROOF_SHOW
        t["shown"] = t["shown"] or t["proof"] >= enough

    def key(self, t):
        if t["group"] != "drop":
            return "token_link" if t["group"] == "link" else "lob"
        return self.names[1 + int(np.argmax(t["votes"][1:]))]   # 0 is "nothing"

    def visible(self, now):
        return visible(self.snapshot(), now)

    def snapshot(self):
        return self.at, [(t["id"], t["x"], t["y"], t["box"], t["box"], *t["speed"], self.key(t))
                         for t in self.tracks if t["shown"] and not t["double"]]


def visible(snapshot, now):
    """(id, x, y, w, h, kind) of every box, moved ahead to the moment it appears on the screen."""
    at, tracks = snapshot
    if at is None:
        return []
    lead = min(max(now - at, 0.0) + LEAD, 0.08)
    return [(i, x + vx * lead, y + vy * lead, w, h, key) for i, x, y, w, h, vx, vy, key in tracks]


class Glide:
    """Lets every box glide smoothly to its position, so small measuring errors do not show up as jitter."""

    def __init__(self):
        self.places, self.at = {}, None

    def move(self, snapshot, now):
        boxes = visible(snapshot, now)
        speeds = {t[0]: (t[5], t[6]) for t in snapshot[1]}
        dt = min(max(now - self.at, 0.0), 0.1) if self.at is not None else 0.0
        self.at = now
        pull = 1 - np.exp(-dt / GLIDE)
        places = {}
        for i, x, y, w, h, key in boxes:
            if i in self.places:
                (px, py), (vx, vy) = self.places[i], speeds[i]
                px, py = px + vx * dt, py + vy * dt
                if np.hypot(x - px, y - py) < 0.7 * max(w, h):      # further away: just jump
                    x, y = px + pull * (x - px), py + pull * (y - py)
            places[i] = (x, y)
        self.places = places
        return [(b[0], *places[b[0]], *b[3:]) for b in boxes]

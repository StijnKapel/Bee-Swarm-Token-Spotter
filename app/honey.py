"""Honey counter: reads the honey bar at the top of the game and works out honey per hour. No drawing, no Windows."""
import base64
import json
import re
import threading
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np

from hive import amount

HERE = Path(__file__).parent
FILE = HERE / "honey.json"
LOOKS = json.loads((HERE / "data" / "honey_looks.json").read_text())
WORD = np.frombuffer(base64.b64decode(LOOKS["word"]), np.uint8).reshape(LOOKS["word_size"])     # "Honey", 3 times too big
DIGITS = np.stack([np.frombuffer(base64.b64decode(d), np.uint8) for d in LOOKS["digits"]]).astype(np.float32)
SCALES = (1, 1.25, 1.5, .8, 2, 1.12, 1.75, .9, 2.5, .7, 3)       # Roblox makes the bar larger with display scaling
HOUR, STEP = 3600, 300                                          # the graph: an hour in pieces of five minutes
GAP = 300                                                       # bar out of sight for longer than this: time stands still


def unit(rows):
    rows = rows - rows.mean(-1, keepdims=True)
    return rows / (np.linalg.norm(rows, axis=-1, keepdims=True) + 1e-6)


DIGITS = unit(DIGITS)


# --- reading
def locate(image, scales=SCALES):
    """Where the word "Honey" is: (x, y, width, height), or None."""
    gray, best = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (0.0, None)
    for scale in scales:
        w, h = round(WORD.shape[1] / 3 * scale), round(WORD.shape[0] / 3 * scale)
        if h >= gray.shape[0] or w >= gray.shape[1]:
            continue
        match = cv2.matchTemplate(gray, cv2.resize(WORD, (w, h), interpolation=cv2.INTER_AREA), cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(match)
        if score > best[0]:
            best = (score, (x, y, w, h))
        if score > .86:
            break
    return best[1] if best[0] > .72 else None


def region(word):
    """The part of the screen with the word and the number behind it: (left, top, right, bottom)."""
    x, y, w, h = word
    return max(x - h // 2, 0), max(y - h, 0), x + round(6.2 * w), y + round(2.2 * h)


def number(image, word):
    """The honey behind the word, or None if it cannot be read for certain."""
    x, y, w, h = word
    part = image[max(y - h // 2, 0):y + round(1.7 * h), x + round(1.2 * w):x + round(6.1 * w)].astype(np.float32)
    if not part.size:
        return None
    # yellow letters with a black outline on grey: bright, and around them much more red than blue
    yellow = cv2.blur(part[..., 2] - part[..., 0], (3, 3)) > 22
    ink = np.clip((part[..., 2] - 140) / 100, 0, 1) * yellow
    big = 28 / h                                                # always the same size, or small letters stick together
    ink = cv2.resize(ink, None, fx=big, fy=big, interpolation=cv2.INTER_AREA if big < 1 else cv2.INTER_CUBIC)
    parts = cv2.connectedComponentsWithStats((ink > .5).astype(np.uint8), connectivity=8)[2][1:]
    parts = sorted(p[:4].tolist() for p in parts             # what touches the edge is the game behind the bar
                   if p[4] >= 4 and p[1] > 0 and p[1] + p[3] < ink.shape[0])
    tall = next((p[3] for p in parts if .45 * h * big < p[3] < 1.4 * h * big and p[2] > .35 * p[3]), None)   # first digit
    if not tall:
        return None
    loose = []
    for px, py, pw, ph in parts:                                # small digits can touch each other: cut in between
        many = round(pw / (.75 * tall)) if ph > .85 * tall and pw > .95 * tall else 1
        column, edges = ink[py:py + ph, px:px + pw].sum(0), [0]
        for i in range(1, many):
            middle, room = pw * i / many, .15 * tall
            low = max(round(middle - room), edges[-1] + 1)
            edges.append(low + int(column[low:round(middle + room) + 1].argmin()))
        loose += [[px + a, py, b - a, ph] for a, b in zip(edges, edges[1:] + [pw])]
    text, last, first = "", None, None
    for px, py, pw, ph in loose:
        if last is not None and px - last > 1.75 * tall:        # the "(+38,135/sec)" behind it
            if ph > .85 * tall and pw > .4 * ph:
                return None                                     # no, another digit: something is missing in between
            break
        if ph > .85 * tall:
            first = first or (py, ph)
            if abs(py - first[0]) > .12 * tall or pw > .95 * ph or ph > 1.15 * tall:
                return None
            if last is not None and px - last > 1.05 * tall and text[-1] != ",":
                return None
            # same place in the picture for every digit: a 1 is narrow
            cut = cv2.getRectSubPix(ink, (max(round(.8 * ph), 1), ph + max(round(ph / 7), 1)),
                                    (px + pw / 2 - .5, py + ph / 2 - .5))
            match = DIGITS @ unit(cv2.resize(cut, (12, 18), interpolation=cv2.INTER_AREA).ravel()[None])[0]
            best, second = np.argsort(-match)[:2]
            if match[best] < .8 or match[best] - match[second] < .03:
                return None
            text, last = text + str(best), px
        elif text and ph < .7 * tall and pw < .5 * tall and (
                first[0] + .75 * first[1] < py + ph / 2 and py < first[0] + 1.05 * first[1]):
            text += ","
        elif text and ph > .3 * tall:
            return None
    # the commas prove that no digit is missing
    return int(text.replace(",", "")) if re.fullmatch(r"\d{1,3}(,\d{3})*", text) else None


# --- counting
class Meter:
    """Adds up readings of (time in seconds, honey)."""

    def __init__(self):
        self.raw = deque(maxlen=3)
        self.at = self.honey = None                             # the last reading that counted
        self.earned = self.spent = self.active = 0.0
        self.path = deque([(0.0, 0.0)])                         # (active time, earned), one per ten seconds
        self.steps = {}

    def add(self, now, honey):
        """A reading counts once the next one agrees with it, so one mistake changes nothing."""
        if self.raw and now - self.raw[-1][0] > GAP:
            self.raw.clear()
        self.raw.append((now, honey))
        if len(self.raw) == 3:
            (_, a), (at, b), (_, c) = self.raw
            if a <= b <= c or b <= c < a:                       # earned, or just bought something
                self.count(at, b)

    def count(self, at, honey):
        if self.at is not None and at - self.at <= GAP:
            self.active += at - self.at
            gain = honey - self.honey
            if gain < 0:
                self.spent -= gain
            else:
                self.earned += gain
                step = int(self.active // STEP)
                self.steps[step] = self.steps.get(step, 0) + gain
            if self.active - self.path[-1][0] >= 10:
                self.path.append((self.active, self.earned))
                while len(self.path) > 1 and self.path[1][0] <= self.active - HOUR:
                    self.path.popleft()
        self.at, self.honey = at, honey

    def rate(self):
        """Honey per hour over the last hour, or since the start if that is shorter. None in the first minute."""
        since, before = self.path[0]
        return (self.earned - before) / (self.active - since) * HOUR if self.active - since >= 60 else None

    def graph(self):
        """Earned per five minutes, the last hour, oldest first; None: not counting yet."""
        last = int(self.active // STEP)
        return [self.steps.get(i, 0) if i >= 0 else None for i in range(last - HOUR // STEP + 1, last + 1)]

    def facts(self):
        return {"honey": self.honey, "earned": self.earned, "spent": self.spent, "time": self.active,
                "rate": self.rate(), "graph": self.graph()}


class Watcher:
    """Reads the bar once per second in the background. screen(): a camera with .width, .height and .grab(l, t, r, b)."""

    def __init__(self, screen):
        self.screen, self.meter, self.word = screen, Meter(), None
        self.seen, self.facts = False, Meter().facts()          # facts are replaced as a whole, so safe to read any time
        self.stopped = threading.Event()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def restart(self):
        self.meter = Meter()
        self.facts = self.meter.facts()

    def look(self, camera, now):
        """One reading; returns the number of seconds until the next one."""
        if self.word is None:
            top = camera.grab(0, 0, camera.width, camera.height // 4)
            self.word = locate(top)
            if self.word is None:
                self.seen = False
                return 4.0
            self.missed = 0
        left, up, right, down = region(self.word)
        right = min(right, camera.width)
        x, y, w, h = self.word
        honey = number(camera.grab(left, up, right, down), (x - left, y - up, w, h))
        if honey is None:
            self.missed += 1
            if self.missed >= 3:                                # the bar moved or the game is gone
                self.word, self.seen = None, False
            return 1.0
        self.missed, self.seen = 0, True
        meter = self.meter
        meter.add(now, honey)
        if meter is self.meter:
            self.facts = meter.facts()
        return 1.0

    def run(self):
        wait = 0.0
        with self.screen() as camera:
            while not self.stopped.wait(wait):
                try:
                    wait = self.look(camera, time.monotonic())
                except Exception as error:
                    print("reading the honey failed:", repr(error), flush=True)
                    self.word, wait = None, 10.0


# --- the goal
def goal(text):
    """'50b', '2,5 b' or '50.000.000.000' as a number, or None."""
    text = text.strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", text):
        text = re.sub(r"[.,]", "", text)
    return amount(text) or None


def left(facts, wanted):
    """Seconds until the goal; 0: reached, None: unknown."""
    if not wanted or facts["honey"] is None:
        return None
    if facts["honey"] >= wanted:
        return 0
    return (wanted - facts["honey"]) / facts["rate"] * HOUR if facts["rate"] else None


def load():
    try:
        return str(json.loads(FILE.read_text(encoding="utf-8"))["goal"])[:20]
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def save(text):
    try:
        FILE.write_text(json.dumps({"goal": text}), encoding="utf-8")
    except OSError:
        pass

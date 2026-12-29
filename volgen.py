"""Houdt vakjes op bewegende tokens, door de beweging van het hele speelveld te meten.

Als je rent of de camera draait, schuift het veld als een plat vlak over het scherm. Die beweging
(een homografie) is in een paar ms te meten aan de bloemen. Elk vakje schuift daarin mee, ook als het
muntje even dwars staat of het model het mist. Het model corrigeert de plek zodra het klaar is.
"""
import cv2
import numpy as np

PROOF_SHOW = 1.5    # zoveel bewijs (ongeveer: herkende zoekacties) voor een vakje verschijnt
PROOF_MAX = 12.0    # meer bewijs telt niet mee; hiermee overleeft een muntje ongeveer 0,4 s dwars staan
GLIDE = 0.03        # in zoveel seconden glijdt een vakje naar zijn gemeten plek
LEAD = 0.012        # vertraging van het scherm; het vakje wordt zo ver vooruit getekend
MAX_TOKENS = 24
PULL = 0.10         # zo sterk trekt een zoekactie het vakje bij; de veldbeweging doet het echte werk
WINDOW = 0.06       # snelheid meten over zoveel seconden
FIT = 0.35          # hoe sterk de plaatselijke bijstelling (refine) meetelt
MEMORY = 2.5        # over zoveel seconden wordt de vaste grootte van een vakje bepaald (ruim een draai)
STRANGE_SHOW = 5.0  # een drop met onbekend plaatje moet zich langer bewijzen


def warp(H, x, y):
    a, b, c = H @ (x, y, 1.0)
    return a / c, b / c


class Field:
    """Meet hoe het veld verschuift van het vorige naar dit beeld."""

    def __init__(self):
        self.previous = None
        self.repeat = False                                     # was dit precies hetzelfde beeld als net?

    def update(self, frame):
        h, w = frame.shape[:2]
        left, top = int(0.11 * w), int(0.08 * h)                # menu's staan stil, dus niet meetellen
        part = frame[top:int(0.86 * h), left:]
        shrink = max(h / 360, 1.0)                              # klein is genoeg, en even snel op elk scherm
        small = cv2.cvtColor(cv2.resize(part, (int(part.shape[1] / shrink), int(part.shape[0] / shrink)),
                                        interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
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
    """Snelheid over de laatste paar beelden samen: de tijd van een los beeld is niet precies genoeg."""
    last = t["trail"][-1]
    t["trail"] = [p for p in t["trail"] if at - p[0] < WINDOW][-12:] + [(at, last[1] + jump[0], last[2] + jump[1])]
    path = np.array(t["trail"])
    if len(path) < 2:
        return t["speed"]
    when = path[:, 0] - at
    weight = np.exp(when / (0.5 * WINDOW))                      # het nieuwste telt het zwaarst
    when = when - (weight * when).sum() / weight.sum()
    spread = (weight * when * when).sum()
    if spread < 1e-7:
        return t["speed"]
    return tuple(float((weight * when * path[:, d]).sum() / spread) for d in (1, 2))


def between(row, i):
    """Top van een parabool door drie buren: waar ligt de piek precies tussen de pixels?"""
    if i < 1 or i > len(row) - 2:
        return 0.0
    a, b, c = float(row[i - 1]), float(row[i]), float(row[i + 1])
    bend = a - 2 * b + c
    return 0.5 * (a - c) / bend if bend < -1e-9 else 0.0


def gray(frame, x, y, w, h, extra=0):
    """Verkleind grijs plaatje rond een plek, of niets aan de rand van het scherm."""
    x0, y0 = int(x - w / 2 - extra), int(y - h / 2 - extra)
    x1, y1 = x0 + int(w + 2 * extra), y0 + int(h + 2 * extra)
    if x0 < 0 or y0 < 0 or x1 > frame.shape[1] or y1 > frame.shape[0] or x1 - x0 < 16 or y1 - y0 < 16:
        return None
    return cv2.resize(cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), None, fx=.5, fy=.5,
                      interpolation=cv2.INTER_AREA)


def steady(t, at, measured=None):
    """Vaste grootte van het vierkante vakje. Een draaiend muntje lijkt steeds smaller en breder, maar op zijn breedst
    is het altijd even groot: neem dus bijna de grootste maat van de laatste tijd, gecorrigeerd voor zoomen."""
    if measured:
        t["sizes"].append((at, measured / t["zoom"]))
        t["sizes"] = [s for s in t["sizes"] if at - s[0] <= MEMORY][-90:]
    goal = float(np.percentile([s for _, s in t["sizes"]], 90)) * t["zoom"]
    if not t["shown"]:
        t["box"] = goal                                         # nog niet te zien: meteen goed zetten
        return
    off = abs(goal - t["box"]) / t["box"]
    t["resize"] = off > (0.01 if t["resize"] else 0.08)         # kleine verschillen negeren, grote rustig bijwerken
    if t["resize"]:
        t["box"] += 0.12 * (goal - t["box"])


class Tracker:
    """check(frame, plekken) geeft per (x, y, w, h, groep) een zekerheid en, bij drops, de kans per soort.

    groep is "link" (Token Link) of "drop" (lichtblauw muntje); names is de lijst met soorten van het drop-model.
    """

    def __init__(self, check, names=()):
        self.check, self.names = check, list(names)
        self.field = Field()
        self.tracks, self.number = [], 0
        self.since_scan = np.eye(3)      # beweging sinds het beeld waarin nu gezocht wordt
        self.at = None

    def scan_started(self):
        self.since_scan = np.eye(3)

    def step(self, frame, at, found=None, sure_from=0.5):
        """Nieuw beeld (opgenomen op tijd at); found is de uitslag van een klaar gekomen zoekactie."""
        H = self.field.update(frame)
        if self.field.repeat and self.at is not None and at - self.at < 0.06:
            # het spel heeft nog geen nieuw beeld getekend: niet denken dat alles stilstaat
            if found is not None:
                self.merge(frame, self.at, found, sure_from)
                self.one_per_coin()
            return self.tracks
        dt = at - self.at if self.at is not None else 0.0
        self.at = at
        moved = H is not None
        if moved:
            self.since_scan = H @ self.since_scan
        for t in self.tracks:
            if moved:
                x, y = warp(H, t["x"], t["y"])
                # het veld ligt schuin: alleen in de breedte groeit het even hard als het muntje
                left, right = warp(H, t["x"] - 60, t["y"]), warp(H, t["x"] + 60, t["y"])
                t["zoom"] *= min(max(np.hypot(right[0] - left[0], right[1] - left[1]) / 120, 0.9), 1.1)
                jump = (x - t["x"], y - t["y"])
                t["x"], t["y"] = x, y
            else:
                jump = (0.0, 0.0)
            t["speed"] = pace(t, at, jump)
            self.refine(frame, t, at)
            steady(t, at)

        if found is not None:
            self.merge(frame, at, found, sure_from)
        # tussen twee zoekacties door op de plek zelf kijken: zo hoeft een vakje op een trage pc niet te wachten
        self.look_again(frame, at, [t for t in self.tracks if at - t["scored"] >= 0.03], sure_from)
        self.tracks = [t for t in self.tracks if t["proof"] > 0 and self.inside(frame, t)]
        self.one_per_coin()
        return self.tracks

    def one_per_coin(self):
        """Ziet het ene model een Token Link en het andere een drop op dezelfde plek, dan wint de zekerste."""
        ranked = sorted(self.tracks, key=lambda t: -t["trust"])
        for i, t in enumerate(ranked):
            t["double"] = any(not o["double"] and np.hypot(o["x"] - t["x"], o["y"] - t["y"])
                              < 0.5 * max(t["w"], t["h"], o["w"], o["h"]) for o in ranked[:i])

    @staticmethod
    def inside(frame, t):
        h, w = frame.shape[:2]
        if h <= 600:
            return 0 <= t["x"] < w and 0 <= t["y"] < h
        return 0.10 * w <= t["x"] < w and 0.07 * h <= t["y"] < 0.89 * h     # niet over de menu's en de taakbalk

    def refine(self, frame, t, at):
        """Kleine rest wegwerken: het muntje zweeft boven het veld en schuift dus net iets anders."""
        reach = 14
        area = gray(frame, t["x"], t["y"], t["w"], t["h"], reach)
        look = t["look"]
        if area is None or look is None or area.shape[0] < look.shape[0] or area.shape[1] < look.shape[1]:
            t["look"] = gray(frame, t["x"], t["y"], t["w"], t["h"])
            return
        match = cv2.matchTemplate(area, look, cv2.TM_CCOEFF_NORMED)
        _, value, _, (px, py) = cv2.minMaxLoc(match)
        px, py = px + between(match[py], px), py + between(match[:, px], py)    # op een deel van een pixel nauwkeurig
        t["alike"] = value >= 0.55                              # zo niet: opgepakt, of iets ervoor
        if not t["alike"]:
            return
        t["x"] += FIT * (px * 2 - (area.shape[1] - look.shape[1]))
        t["y"] += FIT * (py * 2 - (area.shape[0] - look.shape[0]))
        t["look"] = gray(frame, t["x"], t["y"], t["w"], t["h"])

    def merge(self, frame, at, found, sure_from):
        """De uitslag hoort bij een ouder beeld: eerst meeschuiven met wat het veld sindsdien deed."""
        free = list(self.tracks)
        for score, x, y, w, h, group, chances in sorted(found, key=lambda f: -f[0]):
            x, y = warp(self.since_scan, x, y)
            near = min((t for t in free if t["group"] == group), key=lambda t: np.hypot(t["x"] - x, t["y"] - y), default=None)
            if near and np.hypot(near["x"] - x, near["y"] - y) < 0.6 * max(w, h, near["w"], near["h"]):
                free.remove(near)
                off = np.hypot(near["x"] - x, near["y"] - y)
                part = min(max(PULL, (off - 12) / 25), 1.0)      # kleine sprongetjes van het model dempen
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
                                    "zoom": 1.0, "sizes": [(at, max(w, h))], "box": max(w, h), "resize": False})
        # wat de zoekactie niet zag: op die plek zelf nog eens kijken
        self.look_again(frame, at, free, sure_from)

    def look_again(self, frame, at, tracks, sure_from):
        spots = [(t["x"], t["y"], t["w"], t["h"], t["group"]) for t in tracks]
        for t, (score, chances) in zip(tracks, self.check(frame, spots) if spots else []):
            self.weigh(t, score, chances, at, sure_from)

    def weigh(self, t, score, chances, at, sure_from):
        """Bewijs optellen: een muntje dat steeds herkend is mag even dwars staan, een toevalstreffer niet."""
        step = min(max((at - t["scored"]) * 30, 0.3), 3.0)      # even zwaar bij langzaam of snel zoeken
        t["scored"] = at
        t["trust"] = 0.9 * t["trust"] + 0.1 * score
        if score >= sure_from:
            t["proof"] = min(t["proof"] + step, PROOF_MAX)
        else:
            t["proof"] -= step if t["alike"] else 3 * step
        if chances is not None and score >= sure_from:
            t["votes"] = 0.85 * t["votes"] + score * chances    # de naam is het gemiddelde van veel blikken
        enough = STRANGE_SHOW if self.key(t) == "andere" else PROOF_SHOW
        t["shown"] = t["shown"] or t["proof"] >= enough

    def key(self, t):
        if t["group"] == "link":
            return "token_link"
        return self.names[1 + int(np.argmax(t["votes"][1:]))]   # 0 is "niets"

    def visible(self, now):
        return visible(self.snapshot(), now)

    def snapshot(self):
        return self.at, [(t["id"], t["x"], t["y"], t["box"], t["box"], *t["speed"], self.key(t))
                         for t in self.tracks if t["shown"] and not t["double"]]


def visible(snapshot, now):
    """(id, x, y, w, h, soort) van elk vakje, vooruit geschoven naar het moment dat het op het scherm komt."""
    at, tracks = snapshot
    if at is None:
        return []
    lead = min(max(now - at, 0.0) + LEAD, 0.08)
    return [(i, x + vx * lead, y + vy * lead, w, h, key) for i, x, y, w, h, vx, vy, key in tracks]


class Glide:
    """Laat elk vakje vloeiend naar zijn plek glijden, zodat kleine meetfoutjes niet als schokken te zien zijn."""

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
                if np.hypot(x - px, y - py) < 0.7 * max(w, h):      # verder weg: gewoon verspringen
                    x, y = px + pull * (x - px), py + pull * (y - py)
            places[i] = (x, y)
        self.places = places
        return [(b[0], *places[b[0]], *b[3:]) for b in boxes]

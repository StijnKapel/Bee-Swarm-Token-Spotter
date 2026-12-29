"""Token Link Finder: herkent tokens en drops met kleine AI-modellen. Klikt en beweegt nooit zelf."""
import ctypes, json, os, threading, time, tkinter as tk
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import cv2, mss, numpy as np

import soorten
import systeem
from venster import Panel, draw_boxes
from volgen import MAX_TOKENS, Field, Glide, Tracker, between, visible

try:
    import onnxruntime as ort       # veel sneller dan OpenCV, en kan op de videokaart rekenen
except Exception:
    ort = None

try:
    import dxcam                    # snelle schermopname, alleen op Windows
except Exception:
    dxcam = None

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # juiste coordinaten bij schaling
    ctypes.windll.winmm.timeBeginPeriod(1)          # nauwkeurige wachttijden
except Exception:
    pass

def full_speed():
    """Windows remt programma's op de achtergrond af (het spel staat vooraan); dat hier uitzetten."""
    try:
        k = ctypes.windll.kernel32
        me = ctypes.c_void_p(-1)                                  # dit proces
        state = (ctypes.c_ulong * 3)(1, 1, 0)                     # niet afknijpen
        k.SetProcessInformation(me, 4, ctypes.byref(state), ctypes.sizeof(state))
        k.SetPriorityClass(me, 0x8000)                            # iets boven normaal
    except Exception:
        pass


full_speed()

KEY = "#010101"     # deze kleur wordt doorzichtig
PART = 30           # seconden per videobestand, zodat ze klein genoeg blijven om te bekijken
RECORD_FPS = 15     # beelden per seconde in een opname
RECORD_MAX = 180    # een opname stopt vanzelf na zoveel seconden
HOLD = 0.3          # zo lang blijft het vak staan als het token even niet te zien is


cv2.setNumThreads(max(2, (os.cpu_count() or 4) // 2))   # de helft van de processor, de rest is voor het spel


def grab(sct, region=None):
    shot = np.asarray(sct.grab(region or sct.monitors[1]))
    # Echt omzetten naar 3 kanalen. Een "uitsnede" [:, :, :3] laat OpenCV het hele scherm
    # opnieuw kopieren bij elk vakje dat gecontroleerd wordt (tientallen keren per zoekactie).
    if shot.shape[2] == 4:
        return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)
    return np.ascontiguousarray(shot)


MIN_SCORE = 0.50     # zekerheid van de tweede controle; met de schuif aan te passen
MIN_FIRST = 0.10     # het eerste model mag ruim kiezen, de controle filtert
MIN_DROP = 0.25      # hetzelfde, voor de lichtblauwe muntjes
HERE = Path(__file__).parent
MODEL = np.fromfile(HERE / "token_model.onnx", np.uint8)
CHECK = np.fromfile(HERE / "check_model.onnx", np.uint8)
DROPS = np.fromfile(HERE / "drop_model.onnx", np.uint8)
LOCAL = threading.local()


TIMING = {"ms": 0.0, "eerste": 0.0, "controle": 0.0, "vakken": 0, "op": "processor"}
BEST, PICKING = [], threading.Lock()
THREADS = max(2, (os.cpu_count() or 4) // 2)      # voor zoeken op de processor


def session(data, device=-1, threads=0):
    """device -1 is de processor, 0 en hoger een videokaart."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads or max(2, (os.cpu_count() or 4) // 4)
    providers = ["CPUExecutionProvider"]
    if device >= 0:
        options.enable_mem_pattern = False          # nodig voor DirectML
        providers.insert(0, ("DmlExecutionProvider", {"device_id": device}))
    return ort.InferenceSession(data.tobytes(), options, providers=providers)


def best_device():
    """Meet eenmalig wat het snelst zoekt: de processor of een van de videokaarten.

    Nodig omdat Windows een programma op de achtergrond op de ingebouwde (trage) grafische chip kan zetten.
    """
    global THREADS
    if not ort:
        return -1
    with PICKING:
        if not BEST:
            blob = np.zeros((1, 3, 560, 1136), np.float32)
            found = []
            gpus = range(4) if "DmlExecutionProvider" in ort.get_available_providers() else []
            some = [(-1, n) for n in sorted({2, 4, THREADS}) if n <= THREADS]
            for device, threads in [*some, *((g, 2) for g in gpus)]:
                try:
                    net = session(MODEL, device, threads)
                    if device >= 0 and net.get_providers()[0] != "DmlExecutionProvider":
                        continue
                    net.run(None, {"x": blob})                  # opstarten telt niet mee
                    start = time.perf_counter()
                    for _ in range(3):
                        net.run(None, {"x": blob})
                    found.append((time.perf_counter() - start, device, threads))
                except Exception:
                    pass
            quickest = min(found, default=(0, -1, THREADS))
            BEST.append(quickest[1])
            # op de processor: niet meer kernen bezet houden dan echt helpt
            enough = [f[2] for f in found if f[1] < 0 and f[0] <= 1.25 * min(q[0] for q in found if q[1] < 0)]
            THREADS = min(enough, default=THREADS)
            TIMING["op"] = f"videokaart {BEST[0]}" if BEST[0] >= 0 else "processor"
    return BEST[0]


def run(name, blob, big=False):
    """Draait een van de drie modellen. Elke thread krijgt zijn eigen kopie."""
    if not hasattr(LOCAL, "nets"):
        LOCAL.nets = {}
    key = (name, big)
    data = {"zoek": MODEL, "controle": CHECK, "soort": DROPS}[name]
    if ort:
        if key not in LOCAL.nets:
            if big:                                 # het hele scherm: op het snelste apparaat
                LOCAL.nets[key] = session(data, best_device(), THREADS)
            else:
                LOCAL.nets[key] = session(data)
        return LOCAL.nets[key].run(None, {"x": blob})[0]
    if key not in LOCAL.nets:
        LOCAL.nets[key] = cv2.dnn.readNetFromONNX(data)
    net = LOCAL.nets[key]
    if name == "zoek":
        net.setInput(blob)
        return net.forward()
    out = []
    for one in blob:                                # OpenCV: een voor een
        net.setInput(one[None])
        out.append(net.forward().copy())
    return np.concatenate(out)


def cuts(img, spots):
    """Uitsneden van 64x64 op volle scherpte rond elke plek (x, y, breedte, hoogte, ...)."""
    out = []
    for x, y, w, h, *_ in spots:
        side = max(w, h) / 1.1 * 1.4
        M = np.float32([[64 / side, 0, 32 - 64 / side * x], [0, 64 / side, 32 - 64 / side * y]])
        out.append(cv2.warpAffine(img, M, (64, 64), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT))
    return cv2.dnn.blobFromImages(out, 1 / 255)


def check_many(img, spots):
    """Tweede blik op elke plek (x, y, w, h, groep): (zekerheid, kans per soort of None)."""
    out = [None] * len(spots)
    links = [i for i, s in enumerate(spots) if s[4] == "link"]
    drops = [i for i, s in enumerate(spots) if s[4] == "drop"]
    if links:
        for i, score in zip(links, run("controle", cuts(img, [spots[i] for i in links]))[:, 0]):
            out[i] = (float(score), None)
    if drops:
        for i, chances in zip(drops, run("soort", cuts(img, [spots[i] for i in drops]))):
            out[i] = (1.0 - float(chances[0]), chances)
    return out


def candidates(img, min_link, min_drop=9.0, limit=30):
    """Eerste model: alle plekken die op een Token Link of op een drop lijken: (score, x, y, w, h, groep)."""
    H, W = img.shape[:2]
    left, top, scale = 0, 0, 0.5
    if H > 600:                                         # menu's van het spel overslaan
        left, top = int(0.11 * W) // 8 * 8, int(0.08 * H) // 8 * 8
        img = img[top:int(0.86 * H), left:]
        scale = 720 / H                                 # elk scherm even groot maken: het model leerde op 1440p
    small = cv2.resize(img, (int(img.shape[1] * scale), int(img.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    h, w = small.shape[:2]
    small = cv2.copyMakeBorder(small, 0, -h % 4, 0, -w % 4, cv2.BORDER_REFLECT)
    big = small.shape[0] * small.shape[1] > 400_000      # alleen het hele scherm naar de videokaart
    blob = cv2.dnn.blobFromImage(small, 1 / 255)
    try:
        out = run("zoek", blob, big)[0]
    except Exception:
        if not (big and ort and BEST and BEST[0] >= 0):
            raise
        BEST[0], TIMING["op"] = -1, "processor"          # videokaart werkt niet: verder zonder
        LOCAL.nets.pop(("zoek", True), None)
        out = run("zoek", blob, big)[0]
    best = []
    for group, first, least in (("link", 0, min_link), ("drop", 3, min_drop)):
        heat = out[first]
        peaks = (heat == cv2.dilate(heat, np.ones((5, 5), np.uint8))) & (heat >= least)
        hits = []
        for y, x in zip(*np.nonzero(peaks)):
            bw, bh = np.exp(np.clip(out[first + 1:first + 3, y, x], -3, 2)) * 32 / scale
            dx, dy = between(heat[y], x), between(heat[:, x], y)     # fijner dan het raster van 8 pixels
            cx, cy = ((x + dx) * 4 + 1.5) / scale + left, ((y + dy) * 4 + 1.5) / scale + top
            hits.append((float(heat[y, x]), float(cx), float(cy), float(bw) * 1.1, float(bh) * 1.1, group))
        kept = []
        for f in sorted(hits, reverse=True):
            if len(kept) < limit and not any(same(f, b) for b in kept):
                kept.append(f)
        best += kept
    return best


def find_tokens(img, min_score=None, wanted=None):
    """Geeft (score, x, y, breedte, hoogte, groep, kans per soort) van alles wat gevonden is."""
    min_score = MIN_SCORE if min_score is None else min_score
    wanted = soorten.LEARNED if wanted is None else wanted
    began = time.perf_counter()
    found = candidates(img, MIN_FIRST if "token_link" in wanted else 9.0,
                       MIN_DROP if set(wanted) - {"token_link"} else 9.0)
    looked = time.perf_counter()
    hits = [(score, *f[1:], chances) for (score, chances), f in zip(check_many(img, [f[1:] for f in found]), found)
            if score >= min_score]
    if img.shape[0] > 600:
        ended = time.perf_counter()
        TIMING.update(ms=(ended - began) * 1000, eerste=(looked - began) * 1000,
                      controle=(ended - looked) * 1000, vakken=len(found))
    return sorted(hits, key=lambda f: -f[0])[:2 * MAX_TOKENS]


class Camera:
    """Schermopname: dxcam (rechtstreeks van de videokaart, veel sneller) of anders mss."""
    fast = None

    def __enter__(self):
        self.sct = mss.mss()
        screen = self.sct.monitors[1]
        self.name, self.last = "gewone", None
        if dxcam:
            try:
                Camera.fast = Camera.fast or dxcam.create(output_color="BGR")
                test, normal = None, grab(self.sct)
                for _ in range(20):
                    test = self.fast.grab()
                    if test is not None:
                        break
                # alleen gebruiken als het echt hetzelfde beeld geeft (goede scherm, goede kleuren)
                if test is not None and test.shape == (screen["height"], screen["width"], 3) \
                        and np.abs(test[::16, ::16].astype(int) - normal[::16, ::16]).mean() < 40:
                    self.name, self.last = "snelle", test
            except Exception:
                pass
        return self

    def __exit__(self, *_):
        self.sct.close()

    def grab(self):
        if self.name == "snelle":
            try:
                frame = self.fast.grab()
                if frame is not None:
                    self.last = frame
                return self.last                                 # niets nieuws op het scherm
            except Exception:
                self.name = "gewone"
        return grab(self.sct)


def same(a, b):
    """Gaan twee treffers over hetzelfde token?"""
    return np.hypot(a[1] - b[1], a[2] - b[2]) < 0.6 * max(a[3], a[4], b[3], b[4])


def window_flags(win, clickthrough=False, hidden=True):
    """Windows: venster wel of niet meenemen in schermopnames, optioneel klik-doorheen."""
    try:
        u = ctypes.windll.user32
        win.update_idletasks()
        h = u.GetParent(win.winfo_id())
        if clickthrough:
            u.SetWindowLongW(h, -20, u.GetWindowLongW(h, -20) | 0x80000 | 0x20)
        u.SetWindowDisplayAffinity(h, 0x11 if hidden else 0)
    except Exception:
        pass


class App:
    def __init__(self, root):
        self.root = root
        self.running, self.generation = False, 0
        self.settings, self.checking = systeem.Settings(), "start"
        self.f8, self.saved, self.shooting = False, 0, False
        self.fps, self.snapshot, self.shown = 0.0, (None, []), []
        self.glide = Glide()
        self.held = []
        self.camera, self.panel_at = "gewone", 0.0
        self.scans = 0.0
        self.recorder, self.record_stop, self.record_start = None, threading.Event(), 0.0
        self.f7 = self.f9 = False
        self.frozen, self.in_view = False, False     # stilgezet; zichtbaar voor schermopnames
        self.snip_until = 0.0                        # tot dan zichtbaar vanwege Windows + Shift + S
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.title("Token Link Finder")
        root.attributes("-topmost", True)
        self.wanted, score = soorten.load()
        self.set_score(score)
        self.panel = Panel(root, score, self.wanted, on_start=self.toggle, on_record=self.record,
                           on_save=self.save_shot, on_view=self.toggle_view, on_score=self.set_score, on_kinds=self.set_kinds)

        self.overlay = tk.Toplevel(root)
        with mss.mss() as sct:
            m = sct.monitors[1]
        self.overlay.geometry(f"{m['width']}x{m['height']}+0+0")
        self.overlay.overrideredirect(True)
        self.overlay.attributes("-topmost", True)
        self.overlay.attributes("-transparentcolor", KEY)
        self.canvas = tk.Canvas(self.overlay, bg=KEY, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        window_flags(self.overlay, clickthrough=True)
        window_flags(root)
        threading.Thread(target=self.check_system, daemon=True).start()
        self.draw()

    def check_system(self):
        """Eenmalig bij het opstarten; tot die tijd kan er niet gestart worden."""
        def say(what):
            self.checking = what

        try:
            self.settings, report = systeem.check(Camera, Field, best_device, find_tokens, say)
            print(report, flush=True)
        except Exception as error:
            print("systeemcheck mislukt, standaardinstellingen:", error, flush=True)
        self.checking = ""

    def set_score(self, value):
        global MIN_SCORE
        MIN_SCORE = float(value)

    def set_kinds(self, wanted):
        self.wanted = wanted
        soorten.save(self.wanted, MIN_SCORE)

    def stop(self):
        self.running, self.held = False, []
        self.generation += 1  # oude zoekthread stopt vanzelf
        self.glide = Glide()
        self.snapshot = (None, [])

    def toggle(self):
        if self.checking:
            return
        if self.running:
            self.stop()
            return
        self.running = True
        self.generation += 1
        threading.Thread(target=self.detect, args=(self.generation,), daemon=True).start()

    def detect(self, generation):
        tracker = Tracker(check_many, soorten.CLASSES)
        pending, last_scan, next_tick, last_new = None, 0.0, time.perf_counter(), 0.0
        with Camera() as camera, ThreadPoolExecutor(1) as background:
            self.camera = camera.name
            while generation == self.generation:
                if self.frozen:                                  # anders ziet de app zijn eigen vakjes
                    time.sleep(0.01)
                    continue
                began = time.perf_counter()
                frame = camera.grab()
                found = None
                if pending is not None and pending.done():
                    found, pending = pending.result(), None
                # lage grens voor muntjes die we al volgen; nieuwe moeten boven de strengheid komen
                tracker.step(frame, began, found, MIN_SCORE)
                if pending is None and began - last_scan >= 0.9 * self.settings.pause(TIMING["ms"]):
                    self.scans = 0.8 * self.scans + 0.2 / max(began - last_scan, 1e-3)
                    last_scan = began
                    tracker.scan_started()
                    pending = background.submit(find_tokens, frame, MIN_SCORE * 0.4, self.wanted)
                if generation != self.generation:
                    break
                self.snapshot = tracker.snapshot()
                if tracker.field.repeat:                         # het spel had nog geen nieuw beeld: zo weer kijken
                    time.sleep(0.003)
                    continue
                next_tick = max(next_tick + 1 / self.settings.rate, time.perf_counter())
                time.sleep(max(0.0, next_tick - time.perf_counter()))
                self.fps = 0.9 * self.fps + 0.1 / max(time.perf_counter() - last_new, 1e-3)
                last_new = time.perf_counter()

    @property
    def targets(self):
        """De vakjes van dit moment: (nummer, x, y, breedte, hoogte, soort), alleen wat aan staat."""
        return [t for t in visible(self.snapshot, time.perf_counter()) if soorten.label(t[5])[2] in self.wanted]

    def record(self):
        """Start of stopt een opname van het spel (zonder de vakjes)."""
        if self.recorder and self.recorder.is_alive():
            self.record_stop.set()
            return
        self.record_stop = threading.Event()
        self.record_start = time.perf_counter()
        self.recorder = threading.Thread(target=self.film, args=(self.record_stop,), daemon=True)
        self.recorder.start()

    def film(self, stop):
        """Video in opnames/, met per beeld in een .json wat de app op dat moment aanwees."""
        folder = Path(__file__).with_name("opnames")
        folder.mkdir(exist_ok=True)
        name = folder / time.strftime("opname_%Y%m%d_%H%M%S")
        log, part = [], 0
        with mss.mss() as sct:
            screen = sct.monitors[1]
            def writer(number):
                return cv2.VideoWriter(f"{name}_{number}.mp4", cv2.VideoWriter_fourcc(*"mp4v"), RECORD_FPS,
                                       (screen["width"], screen["height"]))

            video = writer(part)
            if not video.isOpened():
                return
            start = next_tick = time.perf_counter()
            try:
                while not stop.is_set() and time.perf_counter() - start < RECORD_MAX:
                    now = time.perf_counter() - start
                    if int(now // PART) != part:
                        video.release()
                        part = int(now // PART)
                        video = writer(part)
                    video.write(np.ascontiguousarray(grab(sct)))
                    log.append({"t": round(now, 3), "vakjes": [[*(round(float(v)) for v in t[1:5]), t[5]] for t in self.targets],
                                "beelden": round(self.fps), "zoekacties": round(self.scans),
                                "strengheid": MIN_SCORE,
                                "deel": part, "zoek_ms": round(TIMING["ms"]), "op": TIMING["op"],
                                "eerste_ms": round(TIMING["eerste"]), "controle_ms": round(TIMING["controle"]),
                                "vakken": TIMING["vakken"]})
                    next_tick = max(next_tick + 1 / RECORD_FPS, time.perf_counter())
                    time.sleep(max(0.0, next_tick - time.perf_counter()))
            finally:
                video.release()
                info = {"aan": self.running, "kernen": os.cpu_count(), "beelden": log}
                Path(f"{name}.json").write_text(json.dumps(info))

    def close(self):
        soorten.save(self.wanted, MIN_SCORE)
        self.record_stop.set()                    # eerst de video netjes afsluiten
        if self.recorder:
            self.recorder.join(3)
        self.root.destroy()

    def show_in_captures(self, on):
        """Eigen vensters wel of niet zichtbaar voor schermopnames. Zichtbaar kan alleen als het zoeken stilstaat."""
        self.frozen = on
        window_flags(self.root, hidden=not on)
        window_flags(self.overlay, clickthrough=True, hidden=not on)

    def toggle_view(self):
        """F7: vakjes stilzetten en zichtbaar maken, zodat elk programma er een screenshot van kan maken."""
        self.in_view, self.snip_until = not self.in_view, 0.0
        self.show_in_captures(self.in_view)

    def save_shot(self):
        """Foto: het spel met venster en vakjes in schermfotos/, en het schone beeld in debug/ om van te leren."""
        if self.shooting:
            return
        self.shooting = True
        if not self.in_view:
            with mss.mss() as sct:
                self.store("debug", f"{int(time.time())}_schoon", grab(sct))
            self.show_in_captures(True)
        self.root.after(150, self.finish_shot)                   # Windows heeft even nodig om ze te laten zien

    def finish_shot(self):
        try:
            with mss.mss() as sct:
                self.store("schermfotos", time.strftime("foto_%Y%m%d_%H%M%S"), grab(sct))
            self.saved += 1
        finally:
            if not self.in_view and not self.snip_until:
                self.show_in_captures(False)
            self.shooting = False

    @staticmethod
    def store(folder, name, image):
        folder = HERE / folder
        folder.mkdir(exist_ok=True)
        cv2.imencode(".png", image)[1].tofile(folder / f"{name}.png")

    def watch_snip(self, left, right, shift):
        """Windows + Shift ingedrukt: alvast zichtbaar worden, zodat de vakjes er bij de S al op staan."""
        now = time.perf_counter()
        if (left or right) and shift:
            if not self.snip_until and not self.in_view:
                self.show_in_captures(True)
            self.snip_until = now + 2.0
        elif self.snip_until and now > self.snip_until:
            self.snip_until = 0.0
            if not self.in_view and not self.shooting:
                self.show_in_captures(False)

    def keys(self):
        """F7, F8 en F9 werken ook als het spel vooraan staat."""
        try:
            f7, f8, f9 = (bool(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000) for k in (0x76, 0x77, 0x78))
        except Exception:
            return
        self.watch_snip(*(bool(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000) for k in (0x5B, 0x5C, 0x10)))
        if f7 and not self.f7:
            self.toggle_view()
        if f8 and not self.f8:
            self.save_shot()
        if f9 and not self.f9:
            self.record()
        self.f7, self.f8, self.f9 = f7, f8, f9

    def draw(self):
        self.keys()
        if not self.frozen:
            self.held = [t for t in self.glide.move(self.snapshot, time.perf_counter())
                         if soorten.label(t[5])[2] in self.wanted]
        shown = [(t[0], *(round(float(v)) for v in t[1:5]), t[5]) for t in self.held]
        if shown != self.shown:
            self.shown = shown
            draw_boxes(self.canvas, shown)
        now = time.perf_counter()
        if now - self.panel_at > 0.2:                            # het venster zelf hoeft niet zo vaak
            self.panel_at = now
            recording = bool(self.recorder and self.recorder.is_alive())
            where = "de videokaart" if BEST and BEST[0] >= 0 else "de processor"
            facts = "" if self.checking else (f"Systeemcheck: {self.settings.name}\n"
                                              f"zoekt tot {self.settings.scan_rate:.0f} keer per seconde\nop {where}")
            if self.running:
                facts = (f"{self.fps:.0f} beelden/s   {self.scans:.0f} zoekacties/s\n"
                         f"{TIMING['op']}, {TIMING['ms']:.0f} ms\n{self.camera} opname")
            seen = {}
            for t in shown:
                name = soorten.label(t[5])[2]
                seen[name] = seen.get(name, 0) + 1
            self.panel.update(self.running, int(now - self.record_start) if recording else None,
                              seen, self.saved, facts, self.checking, self.in_view)
        self.root.after(8, self.draw)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()

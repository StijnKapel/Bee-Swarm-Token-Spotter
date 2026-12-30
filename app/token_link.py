"""Bee Swarm Token Spotter: recognises tokens and drops with small AI models. Never clicks or moves by itself."""
import ctypes, os, threading, time, tkinter as tk
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import cv2, mss, numpy as np

import honey
import kinds
import system_check
from hive_page import HivePage
from honey_page import HoneyPage
from window import Panel, draw_boxes
from tracking import MAX_TOKENS, Field, Glide, Tracker, between

try:
    import onnxruntime as ort       # much faster than OpenCV, and can use the graphics card
except Exception:
    ort = None

try:
    import dxcam                    # fast screen capture, Windows only
except Exception:
    dxcam = None

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # correct coordinates with display scaling
    ctypes.windll.winmm.timeBeginPeriod(1)          # precise waiting times
except Exception:
    pass

def full_speed():
    """Windows slows down background programs (the game is in front); switch that off for this one."""
    try:
        k = ctypes.windll.kernel32
        me = ctypes.c_void_p(-1)                                  # this process
        state = (ctypes.c_ulong * 3)(1, 1, 0)                     # do not throttle
        k.SetProcessInformation(me, 4, ctypes.byref(state), ctypes.sizeof(state))
        k.SetPriorityClass(me, 0x8000)                            # slightly above normal
    except Exception:
        pass


full_speed()

KEY = "#010101"     # this colour becomes transparent

cv2.setNumThreads(max(2, (os.cpu_count() or 4) // 2))   # half of the processor, the rest is for the game


def grab(sct, region=None):
    shot = np.asarray(sct.grab(region or sct.monitors[1]))
    # Really convert to 3 channels. A view [:, :, :3] makes OpenCV copy the whole screen again
    # for every box that is checked (dozens of times per search).
    if shot.shape[2] == 4:
        return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)
    return np.ascontiguousarray(shot)


MIN_SCORE = 0.50     # confidence of the second check; set with the slider
MIN_FIRST = 0.10     # the first model may choose broadly, the check filters
MIN_DROP = 0.25      # the same, for the light blue coins
LOB_EXTRA = 0.10     # lobs have to beat the strictness by this much: balloons and seeds look a bit like them
HERE = Path(__file__).parent
MODEL = np.fromfile(HERE / "models" / "token_model.onnx", np.uint8)
CHECK = np.fromfile(HERE / "models" / "check_model.onnx", np.uint8)
DROPS = np.fromfile(HERE / "models" / "drop_model.onnx", np.uint8)
LOBS = np.fromfile(HERE / "models" / "lob_model.onnx", np.uint8)
LOCAL = threading.local()


TIMING = {"ms": 0.0, "first": 0.0, "check": 0.0, "spots": 0, "on": "processor"}
BEST, PICKING = [], threading.Lock()
THREADS = max(2, (os.cpu_count() or 4) // 2)      # for searching on the processor


def session(data, device=-1, threads=0):
    """device -1 is the processor, 0 and up a graphics card."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads or max(2, (os.cpu_count() or 4) // 4)
    providers = ["CPUExecutionProvider"]
    if device >= 0:
        options.enable_mem_pattern = False          # needed for DirectML
        providers.insert(0, ("DmlExecutionProvider", {"device_id": device}))
    return ort.InferenceSession(data.tobytes(), options, providers=providers)


def best_device():
    """Measure once what searches fastest: the processor or one of the graphics cards.

    Needed because Windows can put a background program on the (slow) built-in graphics chip.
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
                    net.run(None, {"x": blob})                  # startup does not count
                    start = time.perf_counter()
                    for _ in range(3):
                        net.run(None, {"x": blob})
                    found.append((time.perf_counter() - start, device, threads))
                except Exception:
                    pass
            quickest = min(found, default=(0, -1, THREADS))
            BEST.append(quickest[1])
            # on the processor: do not occupy more cores than actually helps
            enough = [f[2] for f in found if f[1] < 0 and f[0] <= 1.25 * min(q[0] for q in found if q[1] < 0)]
            THREADS = min(enough, default=THREADS)
            TIMING["on"] = f"graphics card {BEST[0]}" if BEST[0] >= 0 else "processor"
    return BEST[0]


def run(name, blob, big=False):
    """Runs one of the four models. Every thread gets its own copy."""
    if not hasattr(LOCAL, "nets"):
        LOCAL.nets = {}
    key = (name, big)
    data = {"search": MODEL, "check": CHECK, "kind": DROPS, "lob": LOBS}[name]
    if ort:
        if key not in LOCAL.nets:
            if big:                                 # the whole screen: on the fastest device
                LOCAL.nets[key] = session(data, best_device(), THREADS)
            else:
                LOCAL.nets[key] = session(data)
        return LOCAL.nets[key].run(None, {"x": blob})[0]
    if key not in LOCAL.nets:
        LOCAL.nets[key] = cv2.dnn.readNetFromONNX(data)
    net = LOCAL.nets[key]
    if name == "search" or name == "lob" and len(blob) == 1:
        net.setInput(blob)
        return net.forward()
    out = []
    for one in blob:                                # OpenCV: one by one
        net.setInput(one[None])
        out.append(net.forward().copy())
    return np.concatenate(out)


def cuts(img, spots):
    """64x64 crops at full sharpness around every spot (x, y, width, height, ...)."""
    out = []
    for x, y, w, h, *_ in spots:
        side = max(w, h) / 1.1 * 1.4
        M = np.float32([[64 / side, 0, 32 - 64 / side * x], [0, 64 / side, 32 - 64 / side * y]])
        out.append(cv2.warpAffine(img, M, (64, 64), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT))
    return cv2.dnn.blobFromImages(out, 1 / 255)


def check_many(img, spots):
    """Second look at every spot (x, y, w, h, group): (confidence, chance per kind or None)."""
    out = [None] * len(spots)
    links = [i for i, s in enumerate(spots) if s[4] == "link"]
    drops = [i for i, s in enumerate(spots) if s[4] == "drop"]
    if links:
        for i, score in zip(links, run("check", cuts(img, [spots[i] for i in links]))[:, 0]):
            out[i] = (float(score), None)
    if drops:
        for i, chances in zip(drops, run("kind", cuts(img, [spots[i] for i in drops]))):
            out[i] = (1.0 - float(chances[0]), chances)
    lobs = [i for i, s in enumerate(spots) if s[4] == "lob"]
    if lobs:                                            # the search model itself, on just that spot
        heat = run("lob", lob_cuts(img, [spots[i] for i in lobs]))[:, 0]
        for i, h in zip(lobs, heat):
            out[i] = (float(h[8:16, 8:16].max()) - LOB_EXTRA, None)
    return out


def lob_cuts(img, spots):
    """96x96 crops around every spot, reduced just like the whole screen is."""
    scale = 720 / img.shape[0] if img.shape[0] > 600 else 0.5
    out = [cv2.warpAffine(img, np.float32([[1 / scale, 0, x - 48 / scale], [0, 1 / scale, y - 48 / scale]]), (96, 96),
                          flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)
           for x, y, *_ in spots]
    return cv2.dnn.blobFromImages(out, 1 / 255)


def shrink(img):
    """The screen as the search models want it: (input, left, top, scale, whether it is the whole screen)."""
    H, W = img.shape[:2]
    left, top, scale = 0, 0, 0.5
    if H > 600:                                         # skip the menus of the game
        left, top = int(0.11 * W) // 8 * 8, int(0.08 * H) // 8 * 8
        img = img[top:int(0.86 * H), left:]
        scale = 720 / H                                 # make every screen the same size: the model was trained on 1440p
    small = cv2.resize(img, (int(img.shape[1] * scale), int(img.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    h, w = small.shape[:2]
    small = cv2.copyMakeBorder(small, 0, -h % 4, 0, -w % 4, cv2.BORDER_REFLECT)
    big = small.shape[0] * small.shape[1] > 400_000      # only the whole screen goes to the graphics card
    return cv2.dnn.blobFromImage(small, 1 / 255), left, top, scale, big


def search(name, blob, big):
    try:
        return run(name, blob, big)[0]
    except Exception:
        if not (big and ort and BEST and BEST[0] >= 0):
            raise
        BEST[0], TIMING["on"] = -1, "processor"          # graphics card does not work: go on without it
        LOCAL.nets.clear()
        return run(name, blob, big)[0]


def peaks_in(out, first, least, group, view, limit=30):
    """The spots in the answer of a search model: (score, x, y, w, h, group), the most certain first."""
    _, left, top, scale, _ = view
    heat = out[first]
    peaks = (heat == cv2.dilate(heat, np.ones((5, 5), np.uint8))) & (heat >= least)
    hits = []
    for y, x in zip(*np.nonzero(peaks)):
        bw, bh = np.exp(np.clip(out[first + 1:first + 3, y, x], -3, 2)) * 32 / scale
        dx, dy = between(heat[y], x), between(heat[:, x], y)     # finer than the 8 pixel grid
        cx, cy = ((x + dx) * 4 + 1.5) / scale + left, ((y + dy) * 4 + 1.5) / scale + top
        hits.append((float(heat[y, x]), float(cx), float(cy), float(bw) * 1.1, float(bh) * 1.1, group))
    kept = []
    for f in sorted(hits, reverse=True):
        if len(kept) < limit and not any(same(f, b) for b in kept):
            kept.append(f)
    return kept


def candidates(view, min_link, min_drop=9.0):
    """First model: every spot that looks like a Token Link or a drop."""
    out = search("search", view[0], view[4])
    return peaks_in(out, 0, min_link, "link", view) + peaks_in(out, 3, min_drop, "drop", view)


def find_tokens(img, min_score=None, wanted=None):
    """Returns (score, x, y, width, height, group, chance per kind) for everything that was found."""
    min_score = MIN_SCORE if min_score is None else min_score
    wanted = kinds.LEARNED if wanted is None else wanted
    began = time.perf_counter()
    view, coins = shrink(img), set(wanted) - {"lob"}
    found = candidates(view, MIN_FIRST if "token_link" in coins else 9.0,
                       MIN_DROP if coins - {"token_link"} else 9.0) if coins else []
    lobs = peaks_in(search("lob", view[0], view[4]), 0, min_score + LOB_EXTRA, "lob", view) if "lob" in wanted else []
    looked = time.perf_counter()
    hits = [(score, *f[1:], chances) for (score, chances), f in zip(check_many(img, [f[1:] for f in found]), found)
            if score >= min_score]
    hits += [(f[0] - LOB_EXTRA, *f[1:], None) for f in lobs]
    if img.shape[0] > 600:
        ended = time.perf_counter()
        TIMING.update(ms=(ended - began) * 1000, first=(looked - began) * 1000,
                      check=(ended - looked) * 1000, spots=len(found))
    return sorted(hits, key=lambda f: -f[0])[:2 * MAX_TOKENS]


class Camera:
    """Screen capture: dxcam (straight from the graphics card, much faster) or else mss."""
    fast = None

    def __enter__(self):
        self.sct = mss.mss()
        screen = self.sct.monitors[1]
        self.name, self.last = "normal", None
        if dxcam:
            try:
                Camera.fast = Camera.fast or dxcam.create(output_color="BGR")
                test, normal = None, grab(self.sct)
                for _ in range(20):
                    test = self.fast.grab()
                    if test is not None:
                        break
                # only use it if it really gives the same picture (right screen, right colours)
                if test is not None and test.shape == (screen["height"], screen["width"], 3) \
                        and np.abs(test[::16, ::16].astype(int) - normal[::16, ::16]).mean() < 40:
                    self.name, self.last = "fast", test
            except Exception:
                pass
        return self

    def __exit__(self, *_):
        self.sct.close()

    def grab(self):
        if self.name == "fast":
            try:
                frame = self.fast.grab()
                if frame is not None:
                    self.last = frame
                return self.last                                 # nothing new on the screen
            except Exception:
                self.name = "normal"
        return grab(self.sct)


class Corner:
    """Small pieces of the main display, for the honey counter. Has to be used in one thread."""

    def __enter__(self):
        self.sct = mss.mss()
        self.at = self.sct.monitors[1]
        self.width, self.height = self.at["width"], self.at["height"]
        return self

    def __exit__(self, *_):
        self.sct.close()

    def grab(self, left, top, right, bottom):
        return grab(self.sct, {"left": self.at["left"] + left, "top": self.at["top"] + top,
                               "width": right - left, "height": bottom - top})


def same(a, b):
    """Are two hits about the same token?"""
    return np.hypot(a[1] - b[1], a[2] - b[2]) < 0.6 * max(a[3], a[4], b[3], b[4])


def screen_hertz():
    """How often per second the main display refreshes; 60 if that cannot be found."""
    try:
        user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
        user.GetDC.restype = ctypes.c_void_p
        screen = ctypes.c_void_p(user.GetDC(None))
        hertz = gdi.GetDeviceCaps(screen, 116)
        user.ReleaseDC(None, screen)
        return hertz if hertz > 1 else 60
    except Exception:
        return 60


def window_flags(win, clickthrough=False, hidden=True):
    """Windows: include the window in screen captures or not, optionally click-through."""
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
        self.settings, self.checking = system_check.Settings(), "start"
        self.fps, self.snapshot, self.shown = 0.0, (None, []), []
        self.glide = Glide()
        self.hertz, self.draw_ms, self.drawn, self.draws = screen_hertz(), 0.0, 0, 0
        self.held = []
        self.camera, self.panel_at = "normal", 0.0
        self.scans = 0.0
        self.frozen = False                          # boxes on hold and visible for screenshots
        self.snip_until = 0.0                        # visible until then because of Windows + Shift + S
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.title("Bee Swarm Token Spotter")
        root.attributes("-topmost", True)
        self.wanted, score = kinds.load()
        self.set_score(score)
        self.panel = Panel(root, score, self.wanted, on_start=self.toggle,
                           on_score=self.set_score, on_kinds=self.set_kinds, on_page=self.show_page)
        self.hive_page = self.honey_page = None      # made the first time they are opened
        self.watcher = honey.Watcher(Corner)

        self.overlay, self.canvas = self.glass()
        window_flags(root)
        threading.Thread(target=self.check_system, daemon=True).start()
        self.draw()

    def glass(self):
        """A see-through window over the whole main display; clicks go through to the game."""
        window = tk.Toplevel(self.root)
        with mss.mss() as sct:
            m = sct.monitors[1]
        window.geometry(f"{m['width']}x{m['height']}+0+0")
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.attributes("-transparentcolor", KEY)
        canvas = tk.Canvas(window, bg=KEY, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        window_flags(window, clickthrough=True)
        return window, canvas

    def check_system(self):
        """Once at startup; until it is done the search cannot be started."""
        def say(what):
            self.checking = what

        try:
            self.settings, report = system_check.check(Camera, Field, best_device, find_tokens, say)
            print(report, flush=True)
        except Exception as error:
            print("system check failed, using default settings:", error, flush=True)
        self.checking = ""
        self.watcher.start()                         # counts all the time, also while another page is open

    def set_score(self, value):
        global MIN_SCORE
        MIN_SCORE = float(value)

    def set_kinds(self, wanted):
        self.wanted = wanted
        kinds.save(self.wanted, MIN_SCORE)

    def show_page(self, name):
        """Switch between the pages; searching and counting just go on."""
        if name == "Hive" and not self.hive_page:
            self.hive_page = HivePage(self.root, self.show_page, self.capture, window_flags, self.glass)
        if name == "Honey" and not self.honey_page:
            self.honey_page = HoneyPage(self.root, self.show_page, self.watcher)
        for page in (self.panel, self.hive_page, self.honey_page):
            if page:
                page.c.pack_forget()
        {"Hive": self.hive_page, "Honey": self.honey_page}.get(name, self.panel).c.pack()
        self.root.update_idletasks()                 # keep the larger page on the screen
        x = min(self.root.winfo_x(), self.root.winfo_screenwidth() - self.root.winfo_reqwidth() - 20)
        y = min(self.root.winfo_y(), self.root.winfo_screenheight() - self.root.winfo_reqheight() - 80)
        self.root.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    @staticmethod
    def capture():
        """The main display, without our own windows."""
        with mss.mss() as sct:
            return grab(sct)

    def stop(self):
        self.running, self.held = False, []
        self.generation += 1  # the old search thread stops by itself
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
        tracker = Tracker(check_many, kinds.CLASSES)
        pending, last_scan, next_tick, last_new = None, 0.0, time.perf_counter(), 0.0
        with Camera() as camera, ThreadPoolExecutor(1) as background:
            self.camera = camera.name
            while generation == self.generation:
                if self.frozen:                                  # otherwise the app sees its own boxes
                    time.sleep(0.01)
                    continue
                began = time.perf_counter()
                frame = camera.grab()
                found = None
                if pending is not None and pending.done():
                    found, pending = pending.result(), None
                # low limit for coins we already follow; new ones have to beat the strictness
                tracker.step(frame, began, found, MIN_SCORE)
                if pending is None and began - last_scan >= 0.9 * self.settings.pause(TIMING["ms"]):
                    self.scans = 0.8 * self.scans + 0.2 / max(began - last_scan, 1e-3)
                    last_scan = began
                    tracker.scan_started()
                    pending = background.submit(find_tokens, frame, MIN_SCORE * 0.4, self.wanted)
                if generation != self.generation:
                    break
                self.snapshot = tracker.snapshot()
                if tracker.field.repeat:                         # the game had no new frame yet: look again shortly
                    time.sleep(0.003)
                    continue
                next_tick = max(next_tick + 1 / self.settings.rate, time.perf_counter())
                time.sleep(max(0.0, next_tick - time.perf_counter()))
                self.fps = 0.9 * self.fps + 0.1 / max(time.perf_counter() - last_new, 1e-3)
                last_new = time.perf_counter()

    def close(self):
        kinds.save(self.wanted, MIN_SCORE)
        if self.hive_page:
            self.hive_page.stop_showing()
        self.root.destroy()

    def show_in_captures(self, on):
        """Our own windows visible in screen captures or not. Visible only works while searching is on hold."""
        self.frozen = on
        window_flags(self.root, hidden=not on)
        window_flags(self.overlay, clickthrough=True, hidden=not on)

    def watch_snip(self, left, right, shift):
        """Windows + Shift held down: become visible early, so the boxes are there by the time S is pressed."""
        now = time.perf_counter()
        if (left or right) and shift:
            if not self.snip_until:
                self.show_in_captures(True)
            self.snip_until = now + 2.0
        elif self.snip_until and now > self.snip_until:
            self.snip_until = 0.0
            self.show_in_captures(False)

    def keys(self):
        """Also works while the game is in front."""
        try:
            self.watch_snip(*(bool(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000) for k in (0x5B, 0x5C, 0x10)))
        except Exception:
            pass

    def draw(self):
        began = time.perf_counter()
        self.keys()
        if not self.frozen:
            self.held = [t for t in self.glide.move(self.snapshot, time.perf_counter())
                         if kinds.label(t[5])[2] in self.wanted]
        shown = [(t[0], *(round(float(v)) for v in t[1:5]), t[5]) for t in self.held]
        if shown != self.shown:
            self.shown = shown
            draw_boxes(self.canvas, shown)
            self.canvas.update_idletasks()
            self.draw_ms += 0.1 * ((time.perf_counter() - began) * 1000 - self.draw_ms)
        self.drawn += 1
        now = time.perf_counter()
        if now - self.panel_at > 0.2:                            # the window itself does not need to update that often
            self.draws, self.drawn = round(self.drawn / (now - self.panel_at)), 0
            self.panel_at = now
            where = "the graphics card" if BEST and BEST[0] >= 0 else "the processor"
            facts = "" if self.checking else (f"System check: {self.settings.name}\n"
                                              f"searches up to {self.settings.scan_rate:.0f} times per second\non {where}")
            if self.running:
                facts = (f"{self.fps:.0f} frames/s   {self.scans:.0f} searches/s\n"
                         f"{TIMING['on']}, {TIMING['ms']:.0f} ms\n{self.camera} capture, draws {self.draws}x per s")
            seen = {}
            for t in shown:
                name = kinds.label(t[5])[2]
                seen[name] = seen.get(name, 0) + 1
            self.panel.update(self.running, seen, facts, self.checking)
            if self.honey_page and self.honey_page.c.winfo_ismapped():
                self.honey_page.update()
        # drawing more often than the display refreshes reduces delay; if drawing is slow here, do it less often
        pause = 4 if self.hertz > 90 and self.settings.rate >= 60 else 8
        pause = max(pause, 2.5 * self.draw_ms)
        self.root.after(max(round(pause - (time.perf_counter() - began) * 1000), 1), self.draw)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()

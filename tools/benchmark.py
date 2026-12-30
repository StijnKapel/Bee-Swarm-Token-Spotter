"""Measures where the time of a search goes on this PC. The result is written to benchmark.txt."""
import os, platform, subprocess, sys, time
from pathlib import Path

import cv2, mss, numpy as np
import onnxruntime as ort

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "app"))
import token_link as app
lines = []


def say(text):
    print(text, flush=True)
    lines.append(text)


def timed(name, work, times=10):
    try:
        work()                                       # the first run does not count (startup)
        start = time.perf_counter()
        for _ in range(times):
            work()
        say(f"{name}: {(time.perf_counter() - start) / times * 1000:.1f} ms")
    except Exception as error:
        say(f"{name}: failed ({str(error)[:150]})")


def hardware(what):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"(Get-CimInstance {what}).Name -join ' + '"],
                             capture_output=True, text=True, timeout=30)
        return out.stdout.strip()
    except Exception:
        return "?"


say(f"python {platform.python_version()}, onnxruntime {ort.__version__}, {os.cpu_count()} cores")
say(f"processor: {hardware('Win32_Processor')}")
say(f"graphics card: {hardware('Win32_VideoController')}")
say(f"available: {ort.get_available_providers()}")
with mss.mss() as sct:
    timed("screen capture", lambda: app.grab(sct))
    screen = app.grab(sct).copy()
with app.Camera() as camera:
    timed(f"screen capture in the app ({camera.name})", camera.grab, 60)
say(f"screen: {screen.shape[1]}x{screen.shape[0]}")
img = screen[int(.08 * screen.shape[0]):int(.86 * screen.shape[0]), int(.11 * screen.shape[1]):]
half = lambda: cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2), interpolation=cv2.INTER_AREA)
timed("resizing", half)
small = half()
small = small[:small.shape[0] // 4 * 4, :small.shape[1] // 4 * 4]
blob = cv2.dnn.blobFromImage(small, 1 / 255)


def session(model, providers, threads=0, spin=True):
    options = ort.SessionOptions()
    options.enable_mem_pattern = False
    if threads:
        options.intra_op_num_threads = threads
    if not spin:
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(app.MODEL.tobytes() if model == "search" else app.CHECK.tobytes(),
                                options, providers=providers)


for threads in (1, 2, 4, 8):
    for spin in (True, False):
        s = session("search", ["CPUExecutionProvider"], threads, spin)
        timed(f"search processor {threads} threads{'' if spin else ' without spin'}",
              lambda: s.run(None, {"x": blob}))
if "DmlExecutionProvider" in ort.get_available_providers():
    for device in (0, 1):
        try:
            s = session("search", [("DmlExecutionProvider", {"device_id": device})])
            timed(f"search graphics card {device}", lambda: s.run(None, {"x": blob}))
        except Exception:
            say(f"graphics card {device}: not present")
crops = np.random.rand(30, 3, 64, 64).astype(np.float32)
for threads in (1, 4):
    s = session("check", ["CPUExecutionProvider"], threads)
    timed(f"check 30 spots {threads} threads", lambda: s.run(None, {"x": crops}))
timed("full search as in the app", lambda: app.find_tokens(screen, 0.5))
say(f"  app picks: {app.TIMING['on']}")
timed("  only the model in the app", lambda: app.run("search", blob, True))
say(f"  of which first model {app.TIMING['first']:.1f} ms, check {app.TIMING['check']:.1f} ms "
    f"for {app.TIMING['spots']} spots")
(HERE / "benchmark.txt").write_text("\n".join(lines), encoding="utf-8")
print("\nDone. The result is in benchmark.txt")

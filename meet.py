"""Meet op deze pc waar de tijd van een zoekactie in zit. Uitslag komt in meting.txt."""
import os, platform, subprocess, time
from pathlib import Path

import cv2, mss, numpy as np
import onnxruntime as ort
import token_link as app

HERE = Path(__file__).parent
lines = []


def say(text):
    print(text, flush=True)
    lines.append(text)


def timed(name, work, times=10):
    try:
        work()                                       # eerste keer telt niet (opstarten)
        start = time.perf_counter()
        for _ in range(times):
            work()
        say(f"{name}: {(time.perf_counter() - start) / times * 1000:.1f} ms")
    except Exception as error:
        say(f"{name}: lukt niet ({str(error)[:150]})")


def hardware(what):
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"(Get-CimInstance {what}).Name -join ' + '"],
                             capture_output=True, text=True, timeout=30)
        return out.stdout.strip()
    except Exception:
        return "?"


say(f"python {platform.python_version()}, onnxruntime {ort.__version__}, {os.cpu_count()} kernen")
say(f"processor: {hardware('Win32_Processor')}")
say(f"videokaart: {hardware('Win32_VideoController')}")
say(f"beschikbaar: {ort.get_available_providers()}")
with mss.mss() as sct:
    timed("schermopname", lambda: app.grab(sct))
    screen = app.grab(sct).copy()
with app.Camera() as camera:
    timed(f"schermopname in de app ({camera.name})", camera.grab, 60)
say(f"scherm: {screen.shape[1]}x{screen.shape[0]}")
img = screen[int(.08 * screen.shape[0]):int(.86 * screen.shape[0]), int(.11 * screen.shape[1]):]
half = lambda: cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2), interpolation=cv2.INTER_AREA)
timed("verkleinen", half)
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
    return ort.InferenceSession(app.MODEL.tobytes() if model == "zoek" else app.CHECK.tobytes(),
                                options, providers=providers)


for threads in (1, 2, 4, 8):
    for spin in (True, False):
        s = session("zoek", ["CPUExecutionProvider"], threads, spin)
        timed(f"zoeken processor {threads} draden{'' if spin else ' zonder spin'}",
              lambda: s.run(None, {"x": blob}))
if "DmlExecutionProvider" in ort.get_available_providers():
    for device in (0, 1):
        try:
            s = session("zoek", [("DmlExecutionProvider", {"device_id": device})])
            timed(f"zoeken videokaart {device}", lambda: s.run(None, {"x": blob}))
        except Exception as error:
            say(f"videokaart {device}: niet aanwezig")
crops = np.random.rand(30, 3, 64, 64).astype(np.float32)
for threads in (1, 4):
    s = session("controle", ["CPUExecutionProvider"], threads)
    timed(f"controle 30 vakken {threads} draden", lambda: s.run(None, {"x": crops}))
timed("hele zoekactie zoals in de app", lambda: app.find_tokens(screen, 0.5))
say(f"  app kiest: {app.TIMING['op']}")
timed("  alleen het model in de app", lambda: app.run("zoek", blob, True))
say(f"  waarvan eerste model {app.TIMING['eerste']:.1f} ms, controle {app.TIMING['controle']:.1f} ms "
    f"van {app.TIMING['vakken']} vakken")
(HERE / "meting.txt").write_text("\n".join(lines), encoding="utf-8")
print("\nKlaar. De uitslag staat in meting.txt")

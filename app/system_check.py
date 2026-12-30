"""System check: measures how fast this PC is at startup and picks settings to match."""
import statistics
import time
from dataclasses import dataclass

import numpy as np

GPU_SHARE = 0.5         # searching may keep the graphics card busy for at most this share of the time
CPU_SHARE = 0.35        # less on the processor, because the game needs it
SCAN_MAX, SCAN_MIN = 30, 3


@dataclass
class Settings:
    rate: int = 45              # how often per second the boxes are updated
    scan_rate: float = 15       # search the whole screen at most this often per second
    share: float = CPU_SHARE
    name: str = "normal"

    def pause(self, scan_ms):
        """Time between two searches. If searching slows down (busy game), the app searches less often."""
        return min(max(1 / self.scan_rate, scan_ms / 1000 / self.share), 1 / SCAN_MIN)


def choose(scan_ms, on_gpu, capture_ms, motion_ms, fast_capture):
    share = GPU_SHARE if on_gpu else CPU_SHARE
    scan_rate = min(max(1000 * share / scan_ms, SCAN_MIN), SCAN_MAX)
    # fast capture waits for a new frame, which costs no computing time
    work = motion_ms + (3 if fast_capture else capture_ms)
    # measuring motion more than 120 times per second did not make the boxes noticeably better
    rate = 120 if work <= 8 and on_gpu else 60 if work <= 14 else 45 if work <= 24 else 30
    name = "fast" if scan_rate >= 20 and rate >= 45 else "normal" if scan_rate >= 7 else "light"
    return Settings(rate, scan_rate, share, name)


def timed(work, times):
    out = []
    for _ in range(times):
        start = time.perf_counter()
        work()
        out.append((time.perf_counter() - start) * 1000)
    return statistics.median(out)


def check(camera_class, field_class, best_device, search, say):
    """say(text) reports what is being measured. Returns (Settings, report)."""
    say("screen capture")
    with camera_class() as camera:
        frame = camera.grab()
        capture_ms = timed(camera.grab, 12)
        fast = camera.name == "fast"
    say("motion")
    field = field_class()
    # alternate two shifted frames: Field skips identical frames, which would make measuring look free
    pair = [frame, np.roll(frame, 8, axis=1)]
    field.update(pair[1])
    motion_ms = timed(lambda: (pair.reverse(), field.update(pair[1])), 8)
    say("graphics card and processor")
    device = best_device()
    search(frame)                                    # the first run is startup
    scan_ms = timed(lambda: search(frame), 5)
    settings = choose(scan_ms, device >= 0, capture_ms, motion_ms, fast)
    report = (f"system check: screen {frame.shape[1]}x{frame.shape[0]}, capture {capture_ms:.0f} ms "
              f"({camera.name}), motion {motion_ms:.0f} ms, search {scan_ms:.0f} ms on "
              f"{'graphics card ' + str(device) if device >= 0 else 'processor'} -> {settings}")
    return settings, report

"""Systeemcheck: meet bij het opstarten hoe snel deze pc is en kiest daar de instellingen bij."""
import statistics
import time
from dataclasses import dataclass

GPU_SHARE = 0.5         # zoveel van de tijd mag het zoeken de videokaart hoogstens bezig houden
CPU_SHARE = 0.35        # op de processor minder, want die heeft het spel zelf nodig
SCAN_MAX, SCAN_MIN = 30, 3


@dataclass
class Settings:
    rate: int = 45              # zo vaak per seconde worden de vakjes bijgewerkt
    scan_rate: float = 15       # zo vaak per seconde hoogstens het hele scherm doorzoeken
    share: float = CPU_SHARE
    name: str = "normaal"

    def pause(self, scan_ms):
        """Tijd tussen twee zoekacties. Wordt zoeken trager (druk spel), dan zoekt de app vanzelf minder vaak."""
        return min(max(1 / self.scan_rate, scan_ms / 1000 / self.share), 1 / SCAN_MIN)


def choose(scan_ms, on_gpu, capture_ms, motion_ms, fast_capture):
    share = GPU_SHARE if on_gpu else CPU_SHARE
    scan_rate = min(max(1000 * share / scan_ms, SCAN_MIN), SCAN_MAX)
    # de snelle opname wacht op een nieuw beeld; dat is geen rekenwerk
    work = motion_ms + (3 if fast_capture else capture_ms)
    rate = 60 if work <= 14 else 45 if work <= 24 else 30
    name = "snel" if scan_rate >= 20 and rate >= 45 else "normaal" if scan_rate >= 7 else "zuinig"
    return Settings(rate, scan_rate, share, name)


def timed(work, times):
    out = []
    for _ in range(times):
        start = time.perf_counter()
        work()
        out.append((time.perf_counter() - start) * 1000)
    return statistics.median(out)


def check(camera_class, field_class, best_device, search, say):
    """say(tekst) vertelt wat er gemeten wordt. Geeft (Settings, verslag)."""
    say("schermopname")
    with camera_class() as camera:
        frame = camera.grab()
        capture_ms = timed(camera.grab, 12)
        fast = camera.name == "snelle"
    say("beweging")
    field = field_class()
    field.update(frame)
    motion_ms = timed(lambda: field.update(frame), 6)
    say("videokaart en processor")
    device = best_device()
    search(frame)                                    # eerste keer is opstarten
    scan_ms = timed(lambda: search(frame), 5)
    settings = choose(scan_ms, device >= 0, capture_ms, motion_ms, fast)
    report = (f"systeemcheck: scherm {frame.shape[1]}x{frame.shape[0]}, opname {capture_ms:.0f} ms "
              f"({camera.name}), beweging {motion_ms:.0f} ms, zoeken {scan_ms:.0f} ms op "
              f"{'videokaart ' + str(device) if device >= 0 else 'processor'} -> {settings}")
    return settings, report

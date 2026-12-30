"""The Honey page: honey per hour, the last hour as a graph, and when the goal is reached. Only drawing and typing."""
import time

from PIL import ImageDraw

import honey as counter
from hive import nice
from window import (AQUA, DEEP, EDGE, FOAM, HEIGHT, HONEY, HONEY_EDGE, INK, LEFT, MIST, POOL, POOL_UP, WIDTH, Board, coin,
                    pill, shape, words)

INSIDE = LEFT + 44                                               # where the text in the tray begins
RIGHT = WIDTH - 36                                               # and ends
GRAPH = (190, 268)                                               # top and bottom of the bars


def calm(value):
    """Three digits are enough for the big coin; more would keep changing."""
    size = 10 ** max(len(str(int(value))) - 3, 0)
    return nice(round(value / size) * size)


def duration(seconds):
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h {minutes % 60} min"
    return f"{minutes // 1440} days"


def moment(seconds):
    """The time on the clock at which something happens."""
    then = time.localtime(time.time() + seconds)
    return time.strftime("%H:%M", then) if seconds < 86400 else ""


class HoneyPage(Board):
    def __init__(self, root, on_page, watcher):
        super().__init__(root, WIDTH, HEIGHT)
        self.watcher, self.goal, self.typing, self.shown = watcher, counter.load(), False, None
        self.pages("Honey", on_page)
        self.build_left()
        self.build_tray()
        self.entry()
        for keys in ("<Key>", "<space>", "<Return>"):            # the last two are shortcuts on the Tokens page
            root.bind(keys, self.typed, add="+")
        self.c.bind("<Button-1>", self.leave, add="+")
        self.update()

    def build_left(self):
        c, z, mid = self.c, self.z, 20 + LEFT / 2 - 10
        self.big = c.create_image(z(mid), z(150))
        self.state = self.text(mid, 258, "", 17, FOAM, True, "center")
        self.hint = self.text(20, 290, "", 12.5, MIST)
        for name, tint in (("again", POOL_UP), ("again_up", "#2b6f7c")):
            self.picture(name, pill(z(LEFT - 20), z(36), z(18), tint))
        self.again = c.create_image(z(20), z(444), image=self.images["again"], anchor="nw", tags="again")
        self.text(mid, 462, "Start over", 13, FOAM, True, "center", "again")
        self.button("again", self.restart)

    def build_tray(self):
        c, z = self.c, self.z
        self.picture("tray", pill(z(WIDTH - LEFT - 40), z(HEIGHT - 32), z(22), POOL))
        c.create_image(z(LEFT + 24), z(16), image=self.images["tray"], anchor="nw")
        self.text(INSIDE, 30, "Your honey", 13, MIST)
        self.honey = self.text(INSIDE, 45, "", 30, HONEY, True)
        third = (RIGHT - INSIDE) / 3
        self.numbers = {}
        for i, (key, name) in enumerate((("earned", "Earned"), ("spent", "Spent"), ("time", "Counted for"))):
            self.text(INSIDE + i * third, 98, name, 12, MIST)
            self.numbers[key] = self.text(INSIDE + i * third, 113, "", 17, FOAM, True)
        self.text(INSIDE, 156, "Last hour, per 5 minutes", 13, FOAM, True)
        self.most = self.text(RIGHT, 157, "", 12, MIST, anchor="ne")
        self.bars = c.create_image(z(INSIDE), z(GRAPH[0]), anchor="nw")
        self.text(INSIDE, 274, "1 hour ago", 11, MIST)
        self.text(RIGHT, 274, "now", 11, MIST, anchor="ne")
        c.create_line(z(INSIDE), z(306), z(RIGHT), z(306), fill=POOL_UP, width=z(2))
        self.text(INSIDE, 322, "Goal", 16, FOAM, True)
        self.box = c.create_image(z(INSIDE), z(350), anchor="nw", tags="goal")
        c.tag_bind("goal", "<Button-1>", lambda _: self.focus())
        c.tag_bind("goal", "<Enter>", lambda _: c.config(cursor="xterm"))
        c.tag_bind("goal", "<Leave>", lambda _: c.config(cursor=""))
        self.when = self.text(INSIDE + 196, 351, "", 17, FOAM, True)
        self.clock = self.text(INSIDE + 196, 374, "", 12, MIST)
        self.road = c.create_image(z(INSIDE), z(408), anchor="nw")
        self.part = self.text(INSIDE, 426, "", 12, MIST)

    # --- the goal
    def focus(self):
        self.typing = True
        self.root.focus_force()
        self.entry()

    def leave(self, event):
        """A click next to the box ends typing."""
        if self.typing and "goal" not in self.c.gettags("current"):
            self.done()

    def done(self):
        self.typing = False
        counter.save(self.goal)
        self.entry()

    def typed(self, event):
        if not self.typing or not self.c.winfo_ismapped():
            return
        if event.keysym in ("Return", "Escape", "KP_Enter"):
            self.done()
            return
        if event.keysym == "BackSpace":
            self.goal = self.goal[:-1]
        elif event.char and event.char.isprintable() and len(self.goal) < 20:
            self.goal += event.char
        else:
            return
        counter.save(self.goal)
        self.entry()
        self.update()

    def entry(self):
        z, wide, high = self.z, self.z(180), self.z(38)
        image = pill(wide, high, z(19), HONEY if self.typing else EDGE)
        image.alpha_composite(pill(wide - z(4), high - z(4), z(17), DEEP), (z(2), z(2)))
        text = words(self.goal or ("" if self.typing else "for example 50B") or " ", z(15), FOAM if self.goal else MIST)
        room = wide - z(30)
        if text.width > room:
            text = text.crop((text.width - room, 0, text.width, text.height))
        image.alpha_composite(text, (z(15), (high - text.height) // 2))
        if self.typing:
            x = z(16) + (text.width if self.goal else 0)
            ImageDraw.Draw(image).line((x, z(10), x, high - z(10)), fill=HONEY, width=max(z(2), 1))
        self.picture("goal", image)
        self.c.itemconfig(self.box, image=self.images["goal"])

    # --- showing
    def paint(self):
        self.c.itemconfig(self.again, image=self.images["again_up" if self.over == "again" else "again"])

    def restart(self):
        self.watcher.restart()
        self.update()

    def big_coin(self, text, on):
        size = self.z(164)
        face, edge, ink = (HONEY, HONEY_EDGE, INK) if on else ("#2c7480", "#235d67", FOAM)
        image = coin(size, None, face, edge)
        image.alpha_composite(shape(size, size, lambda d: d.ellipse(
            (size * .4, size * .29, size * 3.6, size * 3.43), outline=edge, width=max(size // 22, 2))))
        high = int(size * .34)
        number = words(text, high, ink, True)
        while number.width > size * .7:
            high -= 2
            number = words(text, high, ink, True)
        image.alpha_composite(number, ((size - number.width) // 2, int(size * .465 - number.height / 2)))
        self.picture("big", image)
        self.c.itemconfig(self.big, image=self.images["big"])

    def draw_graph(self, steps):
        z = self.z
        wide, high = z(RIGHT - INSIDE), z(GRAPH[1] - GRAPH[0])
        most, each = max([s for s in steps if s] or [0]), wide / len(steps)

        def draw(d):
            for i, value in enumerate(steps):
                x0, x1 = 4 * (i * each + z(3) * (i > 0)), 4 * ((i + 1) * each - z(3) * (i < len(steps) - 1))
                tall = max(value / most * (high - 1), z(4)) if value and most else z(4)
                color = POOL_UP if value is None else (AQUA if i == len(steps) - 1 else HONEY) if value else EDGE
                d.rounded_rectangle((x0, 4 * (high - tall), x1, 4 * high - 1), min(z(5), tall / 2) * 4, fill=color)

        self.picture("bars", shape(wide, high, draw))
        self.c.itemconfig(self.bars, image=self.images["bars"])
        self.set_text(self.most, f"most: {nice(most)}" if most else "")

    def draw_road(self, part):
        z, wide = self.z, self.z(RIGHT - INSIDE)
        image = pill(wide, z(10), z(5), POOL_UP)
        if part:
            image.alpha_composite(pill(max(int(wide * part), z(10)), z(10), z(5), HONEY))
        self.picture("road", image)
        self.c.itemconfig(self.road, image=self.images["road"])

    def update(self):
        """Called a few times per second; only draws what changed."""
        facts, seen, wanted = self.watcher.facts, self.watcher.seen, counter.goal(self.goal)
        minute = int(facts["time"] // 60)
        now = (facts["honey"], facts["earned"], facts["spent"], minute, facts["rate"] is None, seen, self.goal)
        if now == self.shown:
            return
        before, self.shown = self.shown, now
        rate = facts["rate"]
        coin_now = (calm(rate) if rate is not None else "…" if seen else "?", rate is not None)
        if self.images.get("big_key") != coin_now:
            self.images["big_key"] = coin_now
            self.big_coin(*coin_now)
        self.set_text(self.state, "honey per hour" if rate is not None else "Measuring" if seen else "No honey bar in view")
        if not seen:
            hint = ("I can't see the honey bar now.\nCounting goes on when it is back." if rate is not None else
                    "Put Roblox in full screen on your\nmain display, so the honey bar at\nthe top is visible.")
        elif rate is None:
            hint = "The first number takes about\na minute."
        else:
            hint = ("Average of the last hour." if facts["time"] > counter.HOUR else
                    "Average since the start. Gets better\nthe longer it counts.")
        self.set_text(self.hint, hint)
        self.set_text(self.honey, f"{facts['honey']:,}" if facts["honey"] is not None else "–")
        self.set_text(self.numbers["earned"], nice(facts["earned"]))
        self.set_text(self.numbers["spent"], nice(facts["spent"]))
        self.set_text(self.numbers["time"], duration(facts["time"]))
        if before is None or before[1] != now[1] or before[3] != minute:
            self.draw_graph(facts["graph"])
        self.show_goal(facts, wanted)

    def show_goal(self, facts, wanted):
        time_left = counter.left(facts, wanted)
        part = min((facts["honey"] or 0) / wanted, 1) if wanted else 0
        self.draw_road(part)
        self.set_text(self.part, f"{nice(facts['honey'] or 0)} of {nice(wanted)}, {int(part * 100)}%" if wanted else "")
        when, clock = "", ""
        if self.goal and not wanted:
            when, clock = "I can't read that", "Type a number like 50B or 750M."
        elif not wanted:
            clock = "Type how much honey you want,\nand see when you have it."
        elif time_left == 0:
            when, clock = "Reached!", "You have enough honey."
        elif time_left is None:
            clock = "Time left appears as soon as\nyou earn honey."
        else:
            when = f"{duration(time_left)} left" if time_left >= 60 else "Less than a minute"
            clock = f"around {moment(time_left)}, at this speed" if moment(time_left) else "at this speed"
        self.set_text(self.when, when)
        self.set_text(self.clock, clock, MIST)
        self.c.coords(self.clock, self.z(INSIDE + 196), self.z(374 if when else 353))

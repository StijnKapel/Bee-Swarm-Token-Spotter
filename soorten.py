"""Wat de app kan herkennen: naam, groep en kleur van het vakje. De sleutels horen bij drops.json."""
import json
from pathlib import Path

HERE = Path(__file__).parent
HONEY, PINK, CORAL, AQUA, LILAC = "#ffc53d", "#ff9ad5", "#ff6b4a", "#8ff0f2", "#cdb4ff"

KINDS = {                               # sleutel: (naam, groep, kleur)
    "token_link": ("Token Link", "bij", HONEY),
    "baby_love": ("Baby Love", "bij", PINK),
    "star_treat": ("Star Treat", "drop", CORAL),
    "star_jelly": ("Star Jelly", "drop", CORAL),
    "glue": ("Glue", "drop", CORAL),
    "gumdrops": ("Gumdrops", "drop", CORAL),
    "diamond_egg": ("Diamond Egg", "drop", CORAL),
    "slot_swapper": ("Slot Swapper", "drop", CORAL),
    "enzymes": ("Enzymes", "drop", CORAL),
    "oil": ("Oil", "drop", CORAL),
    "glitter": ("Glitter", "drop", CORAL),
    "red_extract": ("Red Extract", "drop", CORAL),
    "blue_extract": ("Blue Extract", "drop", CORAL),
    "stinger": ("Stinger", "drop", CORAL),
    "andere": ("Andere drops", "rest", LILAC),
    "gewoon": ("Gewone drops", "rest", AQUA),
}
COMMON = {"treat": "Treat", "aardbei": "Strawberry", "bosbes": "Blueberry", "zonnebloempit": "Sunflower Seed",
          "sneeuwvlok": "Snowflake", "pineapple": "Pineapple"}
OTHER = {                               # horen bij de knop "Andere drops", maar krijgen hun eigen naam
    "andere": "Onbekende drop", "ant_pass": "Ant Pass", "basic_egg": "Basic Egg", "bitterberry": "Bitterberry",
    "black_balloon": "Black Balloon", "box_o_frogs": "Box-O-Frogs", "cloud_vial": "Cloud Vial", "coconut": "Coconut",
    "field_dice": "Field Dice", "gingerbread_bear": "Gingerbread Bear", "hard_wax": "Hard Wax",
    "honeysuckle": "Honeysuckle", "jelly_beans": "Jelly Beans", "loaded_dice": "Loaded Dice",
    "magic_bean": "Magic Bean", "marshmallow_bee": "Marshmallow Bee", "micro_converter": "Micro-Converter",
    "moon_charm": "Moon Charm", "neonberry": "Neonberry", "pink_balloon": "Pink Balloon",
    "purple_potion": "Purple Potion", "red_balloon": "Red Balloon", "robo_pass": "Robo Pass",
    "royal_jelly": "Royal Jelly", "rune_shards": "Rune Shards", "silver_egg": "Silver Egg",
    "smooth_dice": "Smooth Dice", "soft_wax": "Soft Wax", "super_smoothie": "Super Smoothie",
    "swirled_wax": "Swirled Wax", "ticket": "Ticket", "tropical_drink": "Tropical Drink", "whirligig": "Whirligig",
    "white_balloon": "White Balloon"}
CLASSES = json.loads((HERE / "drops.json").read_text())["namen"]        # volgorde van het drop-model
LEARNED = {"token_link", "gewoon", *CLASSES} - {"niets"}
FILE = HERE / "instellingen.json"


def label(key):
    """(naam op het vakje, kleur, sleutel van de knop in het venster)"""
    if key in COMMON:
        return COMMON[key], AQUA, "gewoon"
    if key in OTHER:
        return OTHER[key], LILAC, "andere"
    name, _, color = KINDS[key]
    return name, color, key


def load():
    """Wat er aan staat en de strengheid, zoals de vorige keer."""
    wanted, score = {k for k in KINDS if k != "gewoon"}, 0.5
    try:
        saved = json.loads(FILE.read_text())
        wanted = {k for k in KINDS if k not in saved["uit"]}
        score = min(max(float(saved["strengheid"]), 0.05), 0.99)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return wanted, score


def save(wanted, score):
    try:
        FILE.write_text(json.dumps({"uit": [k for k in KINDS if k not in wanted], "strengheid": score}))
    except OSError:
        pass

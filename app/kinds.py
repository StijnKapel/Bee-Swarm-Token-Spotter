"""What the app can recognise: name, group and box colour. The keys match drops.json."""
import json
from pathlib import Path

HERE = Path(__file__).parent
HONEY, PINK, CORAL, AQUA, LILAC, LIME = "#ffc53d", "#ff9ad5", "#ff6b4a", "#8ff0f2", "#cdb4ff", "#b7f26b"

KINDS = {                               # key: (name, group, colour)
    "token_link": ("Token Link", "bee", HONEY),
    "baby_love": ("Baby Love", "bee", PINK),
    "lob": ("Lobs", "bee", LIME),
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
    "other": ("Other drops", "rest", LILAC),
    "common": ("Common drops", "rest", AQUA),
}
COMMON = {"treat": "Treat", "strawberry": "Strawberry", "blueberry": "Blueberry", "sunflower_seed": "Sunflower Seed",
          "snowflake": "Snowflake", "pineapple": "Pineapple"}
OTHER = {                               # belong to the "Other drops" button, but keep their own name
    "other": "Unknown drop", "ant_pass": "Ant Pass", "basic_egg": "Basic Egg", "bitterberry": "Bitterberry",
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
CLASSES = json.loads((HERE / "data" / "drops.json").read_text())["names"]        # order used by the drop model
LEARNED = {"token_link", "lob", "common", *CLASSES} - {"nothing"}
FILE = HERE / "settings.json"


def label(key):
    """(name on the box, colour, key of the button in the window)"""
    if key in COMMON:
        return COMMON[key], AQUA, "common"
    if key in OTHER:
        return OTHER[key], LILAC, "other"
    name, _, color = KINDS[key]
    return "Lob" if key == "lob" else name, color, key


def load():
    """What is switched on and the strictness, as it was last time."""
    wanted, score = {k for k in KINDS if k != "common"}, 0.5
    try:
        saved = json.loads(FILE.read_text())
        wanted = {k for k in KINDS if k not in saved["off"]}
        score = min(max(float(saved["strictness"]), 0.05), 0.99)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return wanted, score


def save(wanted, score):
    try:
        FILE.write_text(json.dumps({"off": [k for k in KINDS if k not in wanted], "strictness": score}))
    except OSError:
        pass

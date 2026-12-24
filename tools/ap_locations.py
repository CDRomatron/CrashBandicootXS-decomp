#!/usr/bin/env python3
"""Writes the Archipelago location and item list (docs/archipelago.md) from
the level data: games/xs/data/levels/levels.json and the rooms' entities.

    python3 tools/ap_locations.py [OUT]     (default: ap_locations.json)

The editor (tools/ApEditor) reads it; an Archipelago world can too. Each
location has its id (the index of gApConfig.rewards: level * 8 + bit, or
256 + a coloured gem's bit), a name, its level and the item the original
game gives for it (the solo-mode default).

- every numbered level: its crystal (bit 0), its crate gem (bit 1) and its
  three relic times (bits 3-5);
- a level with a gem-path gem (a GEM_PATH_GEM in its gem-path room): bit 2;
- a boss: beating it (bit 6), which gives its power;
- a level with a coloured gem (RED_GEM, ... in its rooms, not counting the
  Neo Cortex fight's): 256 + the gem's PROGRESS_BIT_*.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packages" / "crashdata" / "src"))
from crashdata.levels import entity_type_names, read_json, LEVELS_DIR, LEVELS_JSON  # noqa: E402

ITEMS = ["Nothing", "Crystal", "Clear Gem", "Sapphire Relic", "Gold Relic", "Platinum Relic",
         "Red Gem", "Yellow Gem", "Green Gem", "Blue Gem",
         "Turbo Run", "Super Body Slam", "Tornado Spin", "Double Jump"]
COLOR_GEMS = {"RED_GEM": 0, "YELLOW_GEM": 1, "GREEN_GEM": 2, "BLUE_GEM": 3}  # PROGRESS_BIT_*
POWER_ITEMS = {"TURBO_RUN": 10, "SUPER_BODY_SLAM": 11, "TORNADO_SPIN": 12, "DOUBLE_JUMP": 13}
COLOR_GEM_BASE = 256


def room_entities(room, names):
    path = LEVELS_DIR / room / "room.json"
    if not path.exists():
        return []
    return [e["type"] if isinstance(e["type"], str) else names[e["type"]]
            for e in read_json(path)["entities"]]


def title(name):
    return " ".join(w[:1].upper() + w[1:] for w in name.split(" "))


def build():
    """The list, as main() writes it."""
    names = entity_type_names()
    data = read_json(LEVELS_JSON)
    levels, locations = [], []
    numbered = [lv for lv in data["levels"] if "world" in lv and not lv.get("boss")]
    for i, lv in enumerate(data["levels"]):
        name = title(lv["name"])
        is_boss = bool(lv.get("boss"))
        levels.append({"id": i, "constant": lv["constant"], "name": name,
                       "world": lv.get("world"), "boss": is_boss, "numbered": lv in numbered})

        def add(lid, what, item):
            locations.append({"id": lid, "level": i, "name": "%s - %s" % (name, what), "default_item": item})
        if lv in numbered:
            add(i * 8 + 0, "Crystal", 1)
            add(i * 8 + 1, "Crate Gem", 2)
            gem_path = lv.get("gem_path")
            if isinstance(gem_path, str) and "GEM_PATH_GEM" in room_entities(gem_path, names):
                add(i * 8 + 2, "Gem Path Gem", 2)
            add(i * 8 + 3, "Sapphire Relic", 3)
            add(i * 8 + 4, "Gold Relic", 4)
            add(i * 8 + 5, "Platinum Relic", 5)
            rooms = [r for r in lv["rooms"] if isinstance(r, str)]
            for gem, bit in COLOR_GEMS.items():
                if any(gem in room_entities(r, names) for r in rooms):
                    locations.append({"id": COLOR_GEM_BASE + bit, "level": i,
                                      "name": "%s - %s" % (name, title(gem.replace("_", " ").lower())),
                                      "default_item": 6 + bit})
        elif is_boss and "world" in lv:
            power = (lv.get("on_clear") or {}).get("power")
            add(i * 8 + 6, "Boss Beaten", POWER_ITEMS.get(power, 0))
    locations.sort(key=lambda l: l["id"])
    return {"generated_by": "tools/ap_locations.py", "items": ITEMS,
           "other_player_item": 14,  # AP_ITEM_OTHER, only in gApConfig.display
           "levels": levels, "locations": locations,
           "worlds": len(data.get("worlds") or []), "levels_per_world": 5}


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "ap_locations.json")
    doc = build()
    out.write_text(json.dumps(doc, indent=1) + "\n")
    print("%s: %d levels, %d locations" % (out, len(doc["levels"]), len(doc["locations"])))


if __name__ == "__main__":
    main()

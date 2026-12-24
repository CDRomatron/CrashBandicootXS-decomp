#!/usr/bin/env python3
"""Checks and compiles the logic of the in-game seeds,
games/xs/data/ap_logic.json (docs/archipelago.md, "In-game seeds").

    tools/ap_logic.py --check              checks the file
    tools/ap_logic.py --header OUT.h       the tables the generator reads
                                           (engine/src/game/archipelago/ap_seed.cpp);
                                           the build runs this

ap_logic.json:
  boss_crystals             the crystals each world's boss needs (4)
  relics_hold_progression   whether a relic time can hold a progression item
  also_progression          items to keep to the places progression items go,
                            though no rule names them
  levels.<LEVEL>.requires   what every location of a level needs
  levels.<LEVEL>.locations  what one of them needs too, by name: crystal,
                            crate_gem, gem_path_gem, sapphire_relic, gold_relic,
                            platinum_relic, red_gem, yellow_gem, green_gem, blue_gem
  bosses.<LEVEL>.requires   what beating a boss needs, beyond the crystals

A rule is "" (nothing) or names of powers and coloured gems joined with
`and`, `or` and brackets: "double_jump or (tornado_spin and red_gem)". That
a level's world is open (the boss before it beaten) is always needed and
isn't written. Progression items are the crystals and every item that a rule
names.
"""
import argparse
import json
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ap_locations  # noqa: E402

LOGIC_JSON = Path(__file__).resolve().parent.parent / "games" / "xs" / "data" / "ap_logic.json"
# Part of the logic's id: raise it when ap_seed.cpp (and ap_seed.py) make
# another game out of the same seed and rules.
GENERATOR_VERSION = 1
FLAG_BASE = 6  # AP_ITEM_FLAG_BASE: item 6 + n is bit n of a rule's mask
CRYSTAL = 1
MAX_ALTS = 7
LOCATION_BITS = ["crystal", "crate_gem", "gem_path_gem", "sapphire_relic", "gold_relic", "platinum_relic"]
GEMS = ["red_gem", "yellow_gem", "green_gem", "blue_gem"]
COLOR_GEM_BASE = 256


class LogicError(Exception):
    pass


def item_ids():
    return {n.lower().replace(" ", "_"): i for i, n in enumerate(ap_locations.ITEMS)}


def minimal(masks):
    """Drops the alternatives that need all that another one needs."""
    masks = sorted(set(masks))
    return [m for m in masks if not any(o != m and o & m == o for o in masks)]


def parse_rule(text, where):
    """A rule as its alternatives, each a mask of the items it needs."""
    names = {n: i - FLAG_BASE for n, i in item_ids().items() if i >= FLAG_BASE}
    tokens = re.findall(r"[a-z_0-9]+|[()]|\S", text)
    pos = 0

    def fail(why):
        raise LogicError("%s: %s in %r" % (where, why, text))

    def term():
        nonlocal pos
        if pos >= len(tokens):
            fail("something missing at the end")
        t = tokens[pos]
        pos += 1
        if t == "(":
            r = either()
            if pos >= len(tokens) or tokens[pos] != ")":
                fail("a bracket isn't closed")
            pos += 1
            return r
        if t not in names:
            fail("%r isn't a power or a coloured gem (%s)" % (t, ", ".join(names)))
        return [1 << names[t]]

    def both():
        nonlocal pos
        r = term()
        while pos < len(tokens) and tokens[pos] == "and":
            pos += 1
            s = term()
            r = [a | b for a in r for b in s]
        return r

    def either():
        nonlocal pos
        r = both()
        while pos < len(tokens) and tokens[pos] == "or":
            pos += 1
            r = r + both()
        return r

    if not tokens:
        return [0]
    rule = either()
    if pos != len(tokens):
        fail("%r wasn't expected" % tokens[pos])
    return minimal(rule)


def check_keys(d, allowed, where):
    for k in d:
        if k not in allowed:
            raise LogicError("%s: unknown key %r (known: %s)" % (where, k, ", ".join(sorted(allowed))))


def load(path=LOGIC_JSON):
    """The compiled logic: {"boss_crystals", "locations": [{"id", "level",
    "boss", "name", "alts"}] (those that can hold progression first),
    "capable", "progression": [item], "filler": [item], "id"}."""
    src = json.loads(Path(path).read_text(encoding="utf-8"))
    doc = ap_locations.build()
    check_keys(src, {"about", "boss_crystals", "relics_hold_progression", "also_progression", "levels", "bosses"},
               "ap_logic.json")
    bosses = src["boss_crystals"]
    if len(bosses) != doc["worlds"] or not all(isinstance(b, int) and 0 <= b <= 20 for b in bosses):
        raise LogicError("boss_crystals: %d numbers from 0 to 20 are needed" % doc["worlds"])
    by_level = {lv["constant"].replace("LEVEL_", "", 1): lv for lv in doc["levels"]}
    numbered = {n for n, lv in by_level.items() if lv["numbered"]}
    boss_names = {n for n, lv in by_level.items() if lv["boss"] and lv["world"] is not None}
    for key, names in (("levels", numbered), ("bosses", boss_names)):
        check_keys(src[key], names, key)
        if names - set(src[key]):
            raise LogicError("%s: missing %s" % (key, ", ".join(sorted(names - set(src[key])))))

    locations, used = [], 0
    seen = set()
    for loc in doc["locations"]:
        level = doc["levels"][loc["level"]]
        name = level["constant"].replace("LEVEL_", "", 1)
        entry = src["bosses" if level["boss"] else "levels"][name]
        check_keys(entry, {"requires"} if level["boss"] else {"requires", "locations"}, name)
        if loc["id"] >= COLOR_GEM_BASE:
            what = GEMS[loc["id"] - COLOR_GEM_BASE]
        else:
            what = "boss" if level["boss"] else LOCATION_BITS[loc["id"] & 7]
        rule = parse_rule(entry["requires"], name)
        extra = entry.get("locations", {}).get(what)
        if extra is not None:
            seen.add((name, what))
            more = parse_rule(extra, "%s, %s" % (name, what))
            rule = minimal([a | b for a in rule for b in more])
        if len(rule) > MAX_ALTS:
            raise LogicError("%s, %s: more than %d alternatives" % (name, what, MAX_ALTS))
        for m in rule:
            used |= m
        locations.append({"id": loc["id"], "level": loc["level"], "boss": level["boss"], "name": loc["name"],
                          "alts": rule, "relic": what.endswith("_relic"), "default_item": loc["default_item"]})
    for name, entry in src["levels"].items():
        for what in entry.get("locations", {}):
            if (name, what) not in seen:
                raise LogicError("%s has no location %r" % (name, what))

    ids = item_ids()
    progress = {CRYSTAL} | {FLAG_BASE + b for b in range(8) if used >> b & 1}
    for n in src["also_progression"]:
        if n not in ids:
            raise LogicError("also_progression: unknown item %r" % n)
        progress.add(ids[n])
    pool = [loc["default_item"] for loc in locations]
    relics = bool(src["relics_hold_progression"])
    locations.sort(key=lambda loc: loc["relic"] and not relics)  # stable: by id in each half
    capable = sum(1 for loc in locations if relics or not loc["relic"])
    logic = {"boss_crystals": bosses, "locations": locations, "capable": capable,
             "progression": sorted(i for i in pool if i in progress),
             "filler": sorted(i for i in pool if i not in progress)}
    if len(logic["progression"]) > capable:
        raise LogicError("%d progression items for %d places" % (len(logic["progression"]), capable))
    text = json.dumps([GENERATOR_VERSION, bosses, [[c["id"], c["level"], c["alts"]] for c in locations], capable,
                       logic["progression"], logic["filler"]])
    logic["id"] = zlib.crc32(text.encode()) & 0xFFFF
    return logic


def header(logic):
    def row(items):
        return ["    " + ", ".join(str(i) for i in items[n:n + 24]) + "," for n in range(0, len(items), 24)]
    width = max(len(loc["alts"]) for loc in logic["locations"])
    out = ["/* Generated by tools/ap_logic.py from games/xs/data/ap_logic.json. */", "",
           "#define AP_LOGIC_ID 0x%04X" % logic["id"],
           "#define AP_LOGIC_LOCATIONS %d" % len(logic["locations"]),
           "/* the first ones, which can hold a progression item */",
           "#define AP_LOGIC_CAPABLE %d" % logic["capable"],
           "#define AP_LOGIC_PROGRESSION %d" % len(logic["progression"]),
           "#define AP_LOGIC_FILLER %d" % len(logic["filler"]), "",
           "static const u8 sLogicBossCrystals[4] = { %s };" % ", ".join(map(str, logic["boss_crystals"])), "",
           "/* { location id, level, alternatives, { the items each one needs } } */",
           "static const struct ApLogicLocation sLogicLocations[AP_LOGIC_LOCATIONS] = {"]
    for loc in logic["locations"]:
        alts = loc["alts"] + [0] * (width - len(loc["alts"]))
        out.append("    { %d, %d, %d, { %s } }, /* %s */" % (loc["id"], loc["level"], len(loc["alts"]),
                                                           ", ".join("0x%02X" % a for a in alts), loc["name"]))
    out += ["};", "", "static const u8 sLogicProgression[AP_LOGIC_PROGRESSION] = {"] + row(logic["progression"])
    out += ["};", "", "static const u8 sLogicFiller[AP_LOGIC_FILLER] = {"] + row(logic["filler"]) + ["};", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--header")
    ap.add_argument("--logic", default=str(LOGIC_JSON))
    args = ap.parse_args()
    try:
        logic = load(args.logic)
    except (LogicError, KeyError, ValueError) as e:
        sys.exit("ap_logic.json: %s%s" % ("missing " if isinstance(e, KeyError) else "", e))
    if args.header:
        Path(args.header).write_text(header(logic), encoding="utf-8")
    else:
        print("logic %04x: %d locations (%d for progression), %d progression items, %d others"
              % (logic["id"], len(logic["locations"]), logic["capable"], len(logic["progression"]),
                 len(logic["filler"])))


if __name__ == "__main__":
    main()

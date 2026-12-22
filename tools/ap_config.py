#!/usr/bin/env python3
"""Reads or rewrites the Archipelago configuration table (gApConfig,
engine/include/game/archipelago/ap_state.h, docs/archipelago.md) of a
built ROM: the solo/Archipelago bit, the boss thresholds, the level order,
the solo rewards and the items shown in Archipelago mode.

    tools/ap_config.py show ROM.gba
    tools/ap_config.py patch ROM.gba OUT.gba [--solo | --ap] [--bosses 5,10,15,20]
                       [--order 0,1,...,19] [--reward ID=ITEM ...] [--display ID=ITEM ...]
                       [--hide-items | --no-hide-items] [--json CONFIG.json]

A CONFIG.json is {"solo": bool, "hide_items": bool, "boss_crystals": [4],
"level_order": [20], "rewards": {"location id": item id}, "display": {"location
id": item id, 14 for another player's}} (any subset), the editor's format
(tools/ApEditor). A "rewards" or "display" in it is the whole table: an id it
leaves out gets item 0, nothing. The table is found by its magic, "CXSAPCFG".
"""
import argparse
import json
import sys

MAGIC = b"CXSAPCFG"
VERSION = 2
SIZE = 0x234
FLAGS, BOSSES, ORDER, REWARDS, DISPLAY = 0x09, 0x0C, 0x10, 0x24, 0x12C
WORLDS, NUMBERED, REWARD_SLOTS, ITEM_COUNT = 4, 20, 264, 14
ITEM_OTHER = 14  # only in the display table: another player's item
SOLO, HIDE_ITEMS = 1, 2


def find(rom):
    at = rom.find(MAGIC)
    if at < 0 or rom.find(MAGIC, at + 1) >= 0:
        sys.exit("the ROM has %s gApConfig table (magic %r)" % ("no" if at < 0 else "more than one", MAGIC))
    if rom[at + 8] != VERSION:
        sys.exit("gApConfig version %d, this tool knows %d" % (rom[at + 8], VERSION))
    return at


def read(rom):
    at = find(rom)
    t = rom[at:at + SIZE]
    return at, {"solo": bool(t[FLAGS] & SOLO), "hide_items": bool(t[FLAGS] & HIDE_ITEMS),
                "boss_crystals": list(t[BOSSES:BOSSES + WORLDS]),
                "level_order": list(t[ORDER:ORDER + NUMBERED]),
                "rewards": {str(i): v for i, v in enumerate(t[REWARDS:REWARDS + REWARD_SLOTS]) if v},
                "display": {str(i): v for i, v in enumerate(t[DISPLAY:DISPLAY + REWARD_SLOTS]) if v}}


def apply(rom, cfg):
    """Writes the keys of `cfg` (read()'s format) into `rom` (a bytearray)."""
    at = find(rom)
    if "solo" in cfg:
        rom[at + FLAGS] = (rom[at + FLAGS] & ~SOLO) | (SOLO if cfg["solo"] else 0)
    if "hide_items" in cfg:
        rom[at + FLAGS] = (rom[at + FLAGS] & ~HIDE_ITEMS) | (HIDE_ITEMS if cfg["hide_items"] else 0)
    if "boss_crystals" in cfg:
        b = cfg["boss_crystals"]
        assert len(b) == WORLDS and all(0 <= v <= 255 for v in b), "boss_crystals: 4 values 0-255"
        rom[at + BOSSES:at + BOSSES + WORLDS] = bytes(b)
    if "level_order" in cfg:
        o = cfg["level_order"]
        assert sorted(o) == list(range(NUMBERED)), "level_order: a permutation of 0-19"
        rom[at + ORDER:at + ORDER + NUMBERED] = bytes(o)
    if "rewards" in cfg:
        for k, v in cfg["rewards"].items():
            k, v = int(k), int(v)
            assert 0 <= k < REWARD_SLOTS and 0 <= v < ITEM_COUNT, "reward %d=%d" % (k, v)
            rom[at + REWARDS + k] = v
    if "display" in cfg:
        for k, v in cfg["display"].items():
            k, v = int(k), int(v)
            assert 0 <= k < REWARD_SLOTS and 0 <= v <= ITEM_OTHER, "display %d=%d" % (k, v)
            rom[at + DISPLAY + k] = v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("rom")
    p = sub.add_parser("patch")
    p.add_argument("rom")
    p.add_argument("out")
    m = p.add_mutually_exclusive_group()
    m.add_argument("--solo", action="store_true")
    m.add_argument("--ap", action="store_true")
    p.add_argument("--bosses")
    p.add_argument("--order")
    p.add_argument("--reward", action="append", default=[], metavar="ID=ITEM")
    p.add_argument("--display", action="append", default=[], metavar="ID=ITEM")
    p.add_argument("--hide-items", dest="hide_items", action="store_const", const=True)
    p.add_argument("--no-hide-items", dest="hide_items", action="store_const", const=False)
    p.add_argument("--json")
    args = ap.parse_args()
    rom = bytearray(open(args.rom, "rb").read())
    if args.cmd == "show":
        at, cfg = read(rom)
        print("gApConfig at ROM offset %#x (%#x)" % (at, 0x08000000 + at))
        print(json.dumps(cfg, indent=1))
        return
    cfg = json.load(open(args.json)) if args.json else {}
    for table in ("rewards", "display"):  # an id the file leaves out is "nothing" (0)
        if table in cfg:
            cfg[table] = dict({str(i): 0 for i in range(REWARD_SLOTS)}, **cfg[table])
    if args.solo or args.ap:
        cfg["solo"] = args.solo
    if args.bosses:
        cfg["boss_crystals"] = [int(v) for v in args.bosses.split(",")]
    if args.order:
        cfg["level_order"] = [int(v) for v in args.order.split(",")]
    for r in args.reward:
        k, v = r.split("=")
        cfg.setdefault("rewards", {})[k] = v
    for r in args.display:
        k, v = r.split("=")
        cfg.setdefault("display", {})[k] = v
    if args.hide_items is not None:
        cfg["hide_items"] = args.hide_items
    apply(rom, cfg)
    open(args.out, "wb").write(rom)
    print("%s: %s" % (args.out, json.dumps(read(rom)[1])))


if __name__ == "__main__":
    main()

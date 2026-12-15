#!/usr/bin/env python3
"""Reads or rewrites the Archipelago configuration table (gApConfig,
engine/include/game/archipelago/ap_state.h, docs/archipelago.md) of a
built ROM: the solo/Archipelago bit, the boss thresholds, the level order
and the solo rewards.

    tools/ap_config.py show ROM.gba
    tools/ap_config.py patch ROM.gba OUT.gba [--solo | --ap] [--bosses 5,10,15,20]
                       [--order 0,1,...,19] [--reward ID=ITEM ...] [--json CONFIG.json]

A CONFIG.json is {"solo": bool, "boss_crystals": [4], "level_order": [20],
"rewards": {"location id": item id}} (any subset), the editor's format
(tools/ApEditor). The table is found by its magic, "CXSAPCFG".
"""
import argparse
import json
import sys

MAGIC = b"CXSAPCFG"
VERSION = 1
SIZE = 0x12C
FLAGS, BOSSES, ORDER, REWARDS = 0x09, 0x0C, 0x10, 0x24
WORLDS, NUMBERED, REWARD_SLOTS, ITEM_COUNT = 4, 20, 264, 14
SOLO = 1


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
    return at, {"solo": bool(t[FLAGS] & SOLO), "boss_crystals": list(t[BOSSES:BOSSES + WORLDS]),
                "level_order": list(t[ORDER:ORDER + NUMBERED]),
                "rewards": {str(i): v for i, v in enumerate(t[REWARDS:REWARDS + REWARD_SLOTS]) if v}}


def apply(rom, cfg):
    """Writes the keys of `cfg` (read()'s format) into `rom` (a bytearray)."""
    at = find(rom)
    if "solo" in cfg:
        rom[at + FLAGS] = (rom[at + FLAGS] & ~SOLO) | (SOLO if cfg["solo"] else 0)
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
    p.add_argument("--json")
    args = ap.parse_args()
    rom = bytearray(open(args.rom, "rb").read())
    if args.cmd == "show":
        at, cfg = read(rom)
        print("gApConfig at ROM offset %#x (%#x)" % (at, 0x08000000 + at))
        print(json.dumps(cfg, indent=1))
        return
    cfg = json.load(open(args.json)) if args.json else {}
    if args.solo or args.ap:
        cfg["solo"] = args.solo
    if args.bosses:
        cfg["boss_crystals"] = [int(v) for v in args.bosses.split(",")]
    if args.order:
        cfg["level_order"] = [int(v) for v in args.order.split(",")]
    for r in args.reward:
        k, v = r.split("=")
        cfg.setdefault("rewards", {})[k] = v
    apply(rom, cfg)
    open(args.out, "wb").write(rom)
    print("%s: %s" % (args.out, json.dumps(read(rom)[1])))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""The in-game seeds of solo mode outside the game: a seed's spoiler, the same
game as a JSON for tools/ap_config.py and the editor, and the check that seeds
can be finished (docs/archipelago.md, "In-game seeds").

    tools/ap_seed.py show SEED [--original-levels] [--json OUT.json]
    tools/ap_seed.py check COUNT [--original-levels] [--start N]

SEED is what the seed screen writes under the pictures (8 hex digits), or
the pictures' names, first to last: "crystal,red_gem,tnt,...". The logic is
games/xs/data/ap_logic.json's; the screen's "logic" must be the same.

`generate` is engine/src/game/archipelago/ap_seed.cpp in Python, and must give
the same tables. `finish` is a separate, plain walk through the finished
game, which shares no code with it.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ap_locations  # noqa: E402
import ap_logic  # noqa: E402

# sSeedPictures' order (engine/src/game/ui/seed_pictures.cpp)
PICTURES = ["crystal", "clear_gem", "red_gem", "yellow_gem", "green_gem", "blue_gem", "sapphire_relic", "gold_relic",
            "platinum_relic", "wumpa", "aku_aku", "stopwatch", "tnt", "nitro", "question_crate", "arrow_crate"]
MAX_TRIES, MAX_SHUFFLED_TRIES = 240, 200
NUMBERED, PER_WORLD, WORLDS = 20, 5, 4
CRYSTAL, FLAG_BASE = 1, 6
M32 = 0xFFFFFFFF


class Fill:
    def __init__(self, logic, seed, shuffle):
        self.logic, self.locs = logic, logic["locations"]
        self.rng = (seed * 0x9E3779B1 & M32) ^ (0x9E3779B9 if shuffle else 0x7F4A7C15) or 1

    def random(self, n):
        x = self.rng
        x ^= x << 13 & M32
        x ^= x >> 17
        x ^= x << 5 & M32
        self.rng = x
        return (x >> 16) * n >> 16

    def shuffle(self, a):
        for i in range(len(a) - 1, 0, -1):
            j = self.random(i + 1)
            a[i], a[j] = a[j], a[i]

    def reach(self, held, count):
        crystals, items, world = held.count(CRYSTAL), 0, 0
        for i in held:
            if i >= FLAG_BASE:
                items |= 1 << i - FLAG_BASE
        left, reached = list(range(count)), set()
        while True:
            keep = []
            for at in left:
                loc = self.locs[at]
                w = self.page[loc["level"]]
                if (w > world or (loc["boss"] and crystals < self.logic["boss_crystals"][w])
                        or not any(a & items == a for a in loc["alts"])):
                    keep.append(at)
                    continue
                reached.add(at)
                item = self.placed.get(at, 0)
                if item == CRYSTAL:
                    crystals += 1
                elif item >= FLAG_BASE:
                    items |= 1 << item - FLAG_BASE
                if loc["boss"] and world <= w:
                    world = w + 1
            if len(keep) == len(left) or not keep:
                return reached
            left = keep

    def attempt(self, shuffle):
        self.order = list(range(NUMBERED))
        if shuffle:
            self.shuffle(self.order)
        self.page = {lv: i // PER_WORLD for i, lv in enumerate(self.order)}
        self.page.update({NUMBERED + w: w for w in range(WORLDS)})
        prog = list(self.logic["progression"])
        self.placed = {}
        self.shuffle(prog)
        for k, item in enumerate(prog):
            free = sorted(self.reach(prog[k + 1:], self.logic["capable"]) - set(self.placed))
            if not free:
                return False
            self.placed[free[self.random(len(free))]] = item
        if len(self.reach([], len(self.locs))) != len(self.locs):
            return False
        filler = list(self.logic["filler"])
        self.shuffle(filler)
        rest = iter(filler)
        for at in range(len(self.locs)):
            if at not in self.placed:
                self.placed[at] = next(rest)
        return True


def generate(logic, seed, shuffle=True):
    """(tries, level order, {location id: item}), or None."""
    fill = Fill(logic, seed, shuffle)
    for tries in range(1, MAX_TRIES + 1):
        if fill.attempt(shuffle and tries <= MAX_SHUFFLED_TRIES):
            return tries, fill.order, {fill.locs[at]["id"]: i for at, i in fill.placed.items()}
    return None


def finish(logic, order, rewards):
    """Plays the game: rounds of every location open at the start of each.
    Returns the rounds (lists of locations); the last one is what is left
    unreached (empty: the game can be finished)."""
    have, beaten, rounds = [], set(), []
    left = list(logic["locations"])
    while left:
        now = []
        for loc in left:
            if loc["boss"]:
                world = loc["level"] - NUMBERED
                if have.count(CRYSTAL) < logic["boss_crystals"][world]:
                    continue
            else:
                world = order.index(loc["level"]) // PER_WORLD
            if not all(w in beaten for w in range(world)):
                continue
            powers = {i - FLAG_BASE for i in have if i >= FLAG_BASE}
            if any({b for b in range(8) if a >> b & 1} <= powers for a in loc["alts"]):
                now.append(loc)
        if not now:
            break
        for loc in now:
            have.append(rewards[loc["id"]])
            if loc["boss"]:
                beaten.add(loc["level"] - NUMBERED)
        left = [loc for loc in left if loc not in now]
        rounds.append(now)
    return rounds + [left]


def problems(logic, order, rewards):
    out = []
    if sorted(order) != list(range(NUMBERED)):
        out.append("the level order isn't a permutation")
    if sorted(rewards.values()) != sorted(logic["progression"] + logic["filler"]):
        out.append("the items aren't the original game's")
    prog = set(logic["progression"])
    if any(rewards[loc["id"]] in prog for loc in logic["locations"][logic["capable"]:]):
        out.append("a relic holds a progression item")
    left = finish(logic, order, rewards)[-1]
    if left:
        out.append("%d locations can't be reached" % len(left))
    return out


def parse_seed(text):
    if "," in text:
        names = [n.strip() for n in text.split(",")]
        if len(names) != 8 or any(n not in PICTURES for n in names):
            sys.exit("8 pictures are needed, out of: " + ", ".join(PICTURES))
        return int("".join("%x" % PICTURES.index(n) for n in names), 16)
    return int(text, 16) & M32


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("seed")
    s.add_argument("--json")
    c = sub.add_parser("check")
    c.add_argument("count", type=int)
    c.add_argument("--start", type=int, default=0)
    for p in (s, c):
        p.add_argument("--original-levels", action="store_true", help="the level order isn't shuffled")
    args = ap.parse_args()
    logic = ap_logic.load()
    if args.cmd == "check":
        bad, worst = 0, 0
        for seed in range(args.start, args.start + args.count):
            r = generate(logic, seed, not args.original_levels)
            why = ["no game found"] if r is None else problems(logic, r[1], r[2])
            worst = max(worst, r[0] if r else 0)
            if why:
                bad += 1
                print("%08x: %s" % (seed, "; ".join(why)))
        print("%d seeds, %d bad, at most %d tries (logic %04x)" % (args.count, bad, worst, logic["id"]))
        sys.exit(bad != 0)
    seed = parse_seed(args.seed)
    r = generate(logic, seed, not args.original_levels)
    if r is None:
        sys.exit("no game found")
    _, order, rewards = r
    doc = ap_locations.build()
    names = [lv["name"] for lv in doc["levels"]]
    print("seed %08x, logic %04x\n%s\n" % (seed, logic["id"],
                                           ", ".join(PICTURES[seed >> 28 - 4 * i & 15] for i in range(8))))
    for w in range(WORLDS):
        print("World %d: %s; boss %s, %d crystals" % (w + 1, ", ".join(names[v] for v in order[w * 5:w * 5 + 5]),
                                                      names[NUMBERED + w], logic["boss_crystals"][w]))
    prog = set(logic["progression"])
    for n, found in enumerate(finish(logic, order, rewards)[:-1], 1):
        items = [loc for loc in found if rewards[loc["id"]] in prog and rewards[loc["id"]] != CRYSTAL]
        print("\nRound %d: %d locations, %d crystals" % (n, len(found),
                                                       sum(rewards[loc["id"]] == CRYSTAL for loc in found)))
        for loc in items:
            print("  %s: %s" % (loc["name"], doc["items"][rewards[loc["id"]]]))
    print("\nEvery location:")
    for loc in sorted(logic["locations"], key=lambda x: x["id"]):
        print("  %s: %s" % (loc["name"], doc["items"][rewards[loc["id"]]]))
    if args.json:
        cfg = {"solo": True, "boss_crystals": logic["boss_crystals"], "level_order": order,
               "rewards": {str(k): v for k, v in sorted(rewards.items())}}
        Path(args.json).write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Checks the game's own seed generator (docs/archipelago.md, "In-game seeds"):

    tools/ap_seed_test.py [COUNT]      (default 20000; run where the PC port builds)

Compiles engine/src/game/archipelago/ap_seed.cpp for this computer with the
PC port's flags, makes COUNT seeds, half with the level order shuffled, and
for each one checks that tools/ap_seed.py makes the same tables and that its
separate walk through the game reaches every location.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ap_logic  # noqa: E402
import ap_seed  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DRIVER = r'''
extern "C" int printf(const char *, ...);
extern "C" int atoi(const char *);
extern "C" {
#include "core.h"
#include "game/archipelago/ap_state.h"
}
static struct ApConfig t;
int main(int argc, char **argv)
{
    u32 i, k, n = atoi(argv[1]);
    for (i = 0; i < n; i++) {
        u32 seed = i < 64 ? i : i * 2654435761u; /* small ones, then all over */
        int shuffle = i & 1;
        printf("%08x %d %d ", seed, shuffle, (int)ApGenerate(&t, seed, shuffle));
        for (k = 0; k < WORLD_COUNT; k++) printf("%02x", t.bossCrystals[k]);
        for (k = 0; k < LEVEL_NUMBERED_COUNT; k++) printf("%02x", t.levelOrder[k]);
        for (k = 0; k < AP_REWARD_SLOTS; k++) printf("%02x", t.rewards[k]);
        printf("\n");
    }
    return 0;
}
'''
LOGIC = ap_logic.load()


def check(line):
    seed, shuffle, tries, table = line.split()
    table = bytes.fromhex(table)
    order, rewards = list(table[4:24]), table[24:]
    twin = ap_seed.generate(LOGIC, int(seed, 16), shuffle == "1")
    out = []
    if twin is None or twin[0] != int(tries):
        out.append("the game took %s tries, ap_seed.py %s" % (tries, twin and twin[0]))
    elif order != twin[1] or any(rewards[i] != twin[2].get(i, 0) for i in range(len(rewards))):
        out.append("not ap_seed.py's tables")
    if list(table[:4]) != LOGIC["boss_crystals"]:
        out.append("other boss crystals")
    out += ap_seed.problems(LOGIC, order, {loc["id"]: rewards[loc["id"]] for loc in LOGIC["locations"]})
    if shuffle == "0" and order != list(range(20)):
        out.append("the levels were shuffled")
    return seed, int(tries), shuffle, table, out


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory() as d:
        ap = Path(d)
        (ap / "constants").mkdir()
        (ap / "constants" / "ap_logic.h").write_text(ap_logic.header(LOGIC))
        (ap / "driver.cpp").write_text(DRIVER)
        subprocess.run(["c++", "-iquote", d, "-iquote", "engine/include", "-I", "platform/pc/include", "-D", "GAME_XS=1",
                        "-iquote", "build/include", "-O1", "-funsigned-char", "-fno-strict-aliasing", "-fwrapv",
                        "-std=gnu++98", "-w", "-o", d + "/seeds", d + "/driver.cpp",
                        "engine/src/game/archipelago/ap_seed.cpp"], check=True)
        lines = subprocess.run([d + "/seeds", str(count)], check=True, capture_output=True, text=True).stdout.split("\n")[:-1]
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(check, lines, chunksize=200))
    bad = [r for r in results if r[4]]
    for r in bad[:20]:
        print("%s (levels %s): %s" % (r[0], "shuffled" if r[2] == "1" else "original", "; ".join(r[4])))
    for s, name in (("1", "shuffled"), ("0", "original")):
        t = sorted(r[1] for r in results if r[2] == s)
        print("levels %s: %d seeds, tries: mean %.1f, 99%% within %d, most %d; %d different games"
              % (name, len(t), sum(t) / len(t), t[len(t) * 99 // 100], t[-1], len({r[3] for r in results if r[2] == s})))
    print("%d seeds, %d bad (logic %04x)" % (len(results), len(bad), LOGIC["id"]))
    sys.exit(bool(bad) or len(results) != count)


if __name__ == "__main__":
    main()

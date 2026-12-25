# Archipelago support

This branch (`archipelago`) changes the game so that an
[Archipelago](https://archipelago.gg) client can drive it. It is not a
matching build: `make` builds the changed ROM, and `make compare` fails,
as it should. The Archipelago patch is the difference between this ROM
and the original.

For the exact ROM and RAM addresses a randomizer or an Archipelago
client needs, see `docs/ap_integration.md`. To write the Archipelago world,
start with `docs/apworld.md`.

## The idea: two inventories

The game used to keep one progress block (`GameProgress`,
`engine/include/game/level/game_progress.hpp`) for everything. It is now
split in two:

| | what it is | who writes it | what reads it |
|---|---|---|---|
| **local** (`GameProgress`, saved as before) | what was picked up *in this game*: the Archipelago **locations** | the game | the level select's per-level icons (crystal, gems, time), whether a crystal/gem still spawns in a level, whether a boss gives its reward again, which level-select pages are open |
| **received** (`gApState.recv`, a fixed RAM block) | what the player *has*: the Archipelago **items** | the client, by emulator RAM writes | every count (the pause menu's X/20 pages, the save menu's rows, the completion percentage), the boss entries of the level select, the four powers, the coloured gem platforms, the pause menu's powers and gems pages |

So, for example, finishing Jungle Jam with its crystal:

- sets the level's crystal bit in the local block, as before: the level
  select shows the crystal as collected, and the crystal no longer
  spawns in Jungle Jam;
- sets `locations[0]` bit 0 in the shared block, which the client reads
  and sends as a check;
- does **not** add to the crystal count: the pause menu still says 0/20
  and the boss stays hidden until the client raises `recv.crystals`.

## The shared block

`engine/include/game/archipelago/ap_state.h` defines it. It is the top
0x100 bytes of EWRAM, **0x0203FF00** on the GBA (the heap leaves them
out, `mem_heap_init`). The defined part is 0x40 bytes:

| offset | size | name | written by | meaning |
|---:|---:|---|---|---|
| 0x00 | 8 | `magic` | game | `"CXSAP01\0"` once the block is set up (at boot) |
| 0x08 | 1 | `version` | game | 2 |
| 0x09 | 1 | `status` | game | bit 0 ready; bit 1 in game (a game was started or a save loaded); bit 2 solo mode (the game writes `recv` itself: the client must not) |
| 0x0A | 2 | | | reserved |
| 0x0C | 2 | `recv.receivedIndex` | client | the client's own bookkeeping (for example the index of the next item to receive); the game only saves and restores it |
| 0x0E | 1 | `recv.crystals` | client | crystals received |
| 0x0F | 1 | `recv.clearGems` | client | clear gems received (crate gems and gem-path gems) |
| 0x10 | 1 | `recv.sapphireRelics` | client | sapphire relics received |
| 0x11 | 1 | `recv.goldRelics` | client | gold relics received |
| 0x12 | 1 | `recv.platinumRelics` | client | platinum relics received |
| 0x13 | 1 | `recv.items` | client | bit 0 red gem, 1 yellow gem, 2 green gem, 3 blue gem, 4 turbo run, 5 super body slam, 6 tornado spin, 7 double jump |
| 0x14 | 1 | `localFlags` | game | the same bits as `recv.items`, for what was done in this game: bits 0-3 the coloured gems picked up, bits 4-7 the boss that gives that power beaten |
| 0x15 | 3 | | | reserved |
| 0x18 | 32 | `locations[level]` | game | one byte per level id, below |
| 0x38 | 4 | `seed` | game | solo mode: the seed being played ("In-game seeds", below); else 0 |
| 0x3C | 1 | `seedInfo` | game | bit 0: the tables come from `seed`; bit 1: the level order is shuffled too |
| 0x3D | 1 | `seedTries` | game | how many tries the generator took |
| 0x3E | 2 | `logicId` | game | the id of the ROM's seed logic |

Under the block, at **0x0203FC00**, are the tables in use, a copy of the
ROM's configuration table (below). The heap leaves out the top 0x400
bytes of EWRAM for both.

`locations[level]` bits:

| bit | meaning |
|---:|---|
| 0 | the crystal |
| 1 | the crate gem (all crates broken) |
| 2 | the gem-path gem |
| 3 | a time-trial time within the sapphire time |
| 4 | ... within the gold time |
| 5 | ... within the platinum time |
| 6 | the level was won (for a numbered level, also whenever its crystal is in the save; for a boss, also whenever its power bit is) |

A platinum time is within the gold and sapphire times too, so it sets
bits 3-5 together: each level has three relic locations.

The locations follow the *committed* progress: the game updates them
when a level is won (the moment it copies the level's progress into
`saveData`) and when a save is loaded. A crystal picked up in a level
that is then quit is not a check, as it isn't in the original game.

Level ids (`constants/levels.h`, generated): 0-19 the numbered levels,
world by world (0 jungle jam ... 19 final countdown), 20 Dingodile,
21 N. Gin, 22 Tiny, 23 Neo Cortex, 24 Mega-Mix.

| world | levels | boss | boss gives |
|---|---|---|---|
| 1 | 0-4 | 20 Dingodile | super body slam |
| 2 | 5-9 | 21 N. Gin | double jump |
| 3 | 10-14 | 22 Tiny | tornado spin |
| 4 | 15-19 | 23 Neo Cortex | turbo run |

The coloured gems: there are four (red, yellow, green, blue), each in one
level; `localFlags` says which were picked up, and the level select's
per-level gem icon still shows them on the level that has it.

### Writing items

The client writes **absolute values**, not increments: after it
connects, and whenever an item arrives, it computes the counts and the
`items` bits from the full list of received items and writes them. That
is idempotent, so it is safe to repeat (on every reconnect, after a
reset, after a save is loaded).

The game saves the 8 bytes of `recv` with the slot (in the save
record's spare bytes, 8 per slot, then 5 per slot for the seed) and restores them when the slot is
loaded, so a save played without the client keeps its items.
`receivedIndex` is there for a client that prefers to deliver items one
by one: it can store the index of the next item there, and it is saved
and restored with the rest.

The client should wait for the magic (and `status` bit 1 for a game in
progress) before writing: the block is zeroed when the game sets it up
at boot.

## What changed in the game

- **Counts** (`GameProgress::Count*`, `GetCompletionPercent`,
  `game_progress.cpp`): from `recv`. Every block they are called on
  (the pause menu's, the save menu's four rows) shows the received
  counts. The relic totals are three per level now, so the pause menu's
  relic page says X/60 (`3 * RELIC_TOTAL`). The completion percentage
  is the crystals, the gems, the powers and a third of the relics, out
  of COMPLETION_TOTAL (72): 100% with every item. Neo Cortex's "over 99%
  completion" test for Mega-Mix uses it.
- **Boss entries** (`LevelSelect::PlaceItems`): world w's boss shows once
  `recv.crystals >= gApTable.bossCrystals[w]` (5, 10, 15, 20 by
  default; see the configuration table below).
- **Next world** (`LevelSelect::IsNextWorldOpen`): unchanged, still the
  *local* power bit: a world's page opens once the boss before it has
  been beaten in this game.
- **Powers** (`LevelState::HasTurboRun`, `HasSuperBodySlam`,
  `HasTornadoSpin`, `HasDoubleJump`): from `recv.items`. The bosses'
  own "was the reward already given" tests use the local bits instead
  (`LevelState::HasLocalTurboRun`, ...), so beating a boss always gives
  its location, whatever the player has received. Beating a boss still
  shows the power's dialog and cutscene the first time; it no longer
  gives the power.
- **Coloured gems**: the gem pickups in the levels and the level
  select's icons use the local bits (the gem is a location); the gem
  platforms (the paths they open) and the pause menu's gems page use
  `recv.items`.

## The configuration table: solo mode and the level order

`gApConfig` (`ap_state.h`, its defaults in `ap_config.cpp`) is a
0x234-byte ROM table that a patcher rewrites in the built ROM. Find it
by its magic, `CXSAPCFG` (the only copy in the ROM), or by the map
file's `gApConfig`. A patched table takes effect without rebuilding.

At boot, `ApInit` copies the table to RAM, `gApTable` at 0x0203FC00, and
everything reads the copy. It can then change while the game runs: a seed
fills it in solo mode, and a client may write it in Archipelago mode. The
one exception is the mode. `ApIsSolo` always reads it from the ROM.

| offset | size | name | meaning |
|---:|---:|---|---|
| 0x00 | 8 | `magic` | `CXSAPCFG` |
| 0x08 | 1 | `version` | 2 |
| 0x09 | 1 | `flags` | bit 0: **solo mode**; clear: Archipelago mode. Bit 1: the level select hides an item until its location is checked |
| 0x0A | 2 | | reserved |
| 0x0C | 4 | `bossCrystals` | the crystals received that show world w's boss |
| 0x10 | 20 | `levelOrder` | the level id (0-19) on each level-select slot: slot = world × 5 + entry |
| 0x24 | 264 | `rewards` | solo mode: the item each location gives, and is shown as |
| 0x12C | 264 | `display` | Archipelago mode: the item each location is shown as |

**Archipelago mode** (flags bit 0 clear, the default) is as described
above: the client writes `recv`.

**Solo mode** (bit 0 set): the game fills `recv` itself. Each time the
locations change (a level won, a save loaded) it recomputes `recv` from
every checked location and `rewards`, so an item is never given twice
and a loaded save gives the same items. `status` bit 2 says solo mode.

Location ids (the index of `rewards`): `level × 8 + bit`, the bit as in
`locations[level]`; and 256 + a coloured gem's bit for picking it up
(256 red, 257 yellow, 258 green, 259 blue). Item ids:

| id | item | id | item |
|---:|---|---:|---|
| 0 | nothing | 7 | Yellow Gem |
| 1 | Crystal | 8 | Green Gem |
| 2 | Clear Gem | 9 | Blue Gem |
| 3 | Sapphire Relic | 10 | Turbo Run |
| 4 | Gold Relic | 11 | Super Body Slam |
| 5 | Platinum Relic | 12 | Tornado Spin |
| 6 | Red Gem | 13 | Double Jump |

The default table gives what the original game does (a crystal gives a
crystal, both gems a clear gem, each relic time its relic, a boss its
power, a coloured gem itself), so a solo ROM with the defaults plays
like the original.

`tools/ap_locations.py` writes `ap_locations.json`: the 112 real
locations (20 crystals, 20 crate gems, 4 gem-path gems, 60 relic times,
4 bosses, 4 coloured gems) with their ids, names and default items,
from the level data.

**Showing the items** (`ap_display.cpp`): each location looks like the item
it holds, from `rewards` in solo mode and `display` in Archipelago mode.
`display` also takes 14, another player's item, drawn as the Archipelago
icon (sprite bank 56, the only new art).

- The pickups (crystal, crate gem, gem-path gem, coloured gems, and the
  tile a boss drops) keep their original kind, which decides the location
  they check, and their original touch area. Only the bank, animation,
  palette, sparkle and sound change (`ApDressPickup`).
- The screen after a boss (`PowerDialog::Show`) shows the location's item.
- The level select shows an icon for each of a level's locations, relics
  included: in the upper row until it is checked, then in the lower one.
  `AP_CONFIG_HIDE_ITEMS` shows the original icon until then.
- The GBA has 16 sprite palettes and a few rooms use them all. The
  Archipelago icon has its own (`125_archipelago.pal`), as every other item
  does, and `ReservePalette` takes back the slot of an item palette that no live
  sprite uses. A pickup that still found none tries again each frame.

**Level order**: the level select puts `levelOrder[slot]` on each slot
(`LevelSelectEntry::SetLevel`); after a level, the cursor goes back to
that level's slot (`ApLevelSlot`); a world's boss shows, and the world
counts as cleared, from the levels on its own slots. The bosses stay
where they are (the world after a boss opens with that boss's power);
only the 20 numbered levels move. An id over 19 leaves that slot's own
level.

## In-game seeds

A solo ROM shows the seed screen on New Game (`SeedScreen`). It makes the
level order, the boss thresholds and the rewards from a 32-bit seed, so a new
game needs no patching. An Archipelago-mode ROM never shows it.

| key | does |
|---|---|
| left, right | choose one of the eight pictures |
| up, down | change it |
| SELECT | another random seed (the screen opens on one) |
| L | shuffle the levels too, or keep their original order |
| A, START | play the seed |
| R | play without a seed: the ROM's own table |
| B | back to the title |

The pause menu then has a sixth page with the seed's pictures. The pictures
(`sSeedPictures`, `seed_pictures.cpp`) are four bits each. To share a game,
give the pictures (or the eight digits under them) and the levels setting.

**The save** holds only the seed and its settings. Loading makes the tables
again. The slot also keeps the logic's id: a ROM with other rules would make
another game of the same seed, so it refuses the slot with the error sound.
An Archipelago-mode ROM refuses a seeded slot too.

### The logic: `games/xs/data/ap_logic.json`

The rules are data. `tools/ap_logic.py` checks them and compiles them into
`build/include/constants/ap_logic.h` as part of `make`; a mistake stops the
build with a message.

| key | meaning |
|---|---|
| `boss_crystals` | the crystals each world's boss needs, in a seeded game |
| `relics_hold_progression` | whether a relic time may hold something needed to finish (`true` today) |
| `also_progression` | more items to place as progression items though no rule names them; it only matters when `relics_hold_progression` is false, to keep them off the relic times |
| `levels.X.requires` | what every location of level X needs |
| `levels.X.locations` | what one of them needs too (`crystal`, `crate_gem`, `gem_path_gem`, `sapphire_relic`, ..., `red_gem`, ...) |
| `bosses.X.requires` | what the boss needs beyond its crystals |

A rule is `""` or powers and coloured gems joined with `and`, `or` and
brackets, for example `"double_jump or (tornado_spin and red_gem)"`. That a
level's world must be open is built in. Every item a rule names, and the
crystals, become progression items.

The rules today, by the level's number in the original order. "Water/blimp"
levels need nothing for any location. On the others, sapphire and gold need
what the crystal needs, and platinum needs Turbo Run too. "Slam" is Super
Body Slam and "Spin" is Tornado Spin.

| level | crystal | crate gem | gem-path or coloured gem |
|---|---|---|---|
| 1, 4, 5, 11 | - | - | |
| 2, 7, 9, 13, 15, 17, 18 (water/blimp) | - | - | 13, green: - |
| 3 | - | - | path: Red Gem, Double Jump |
| 6 | - | - | path: Blue Gem, Double Jump |
| 8 | - | Slam, Double Jump, Spin, Green Gem | path: the same |
| 10 | - | Double Jump | blue: Double Jump, Spin |
| 12 | Double Jump | Double Jump, Spin, Yellow Gem | path: the same |
| 14 | Double Jump | Double Jump, Slam | |
| 16 | Double Jump | Double Jump | red: Double Jump, Spin |
| 19 | Double Jump | Double Jump | |
| 20 | Double Jump | Double Jump | yellow: Double Jump, Spin |

Beating Neo Cortex needs Double Jump. The other bosses need only their
crystals.

To change the rules:

1. Edit `ap_logic.json` and run `python3 tools/ap_logic.py --check`.
2. Run `python3 tools/ap_seed_test.py`. It must report 0 bad seeds. If the
   tries get near 200, the rules leave too little room.
3. Run `python3 tools/ap_world_data.py`, which writes the rules to
   `docs/ap_world_data.json` for the Archipelago world.
4. Build. The logic id changes, so every seed is a new game and saves of
   older seeds are refused.

### The generator

`ap_seed.cpp` shuffles the levels (if asked), then places each progression
item in a random location that can be reached with the items not placed yet
("assumed fill"). If one has nowhere to go it starts again. The rest of the
original game's items fill the remaining places. `tools/ap_seed.py` is the
same algorithm in Python. Change both together and raise
`GENERATOR_VERSION` in `tools/ap_logic.py`.

Checked with `ap_seed_test.py` on 60,000 seeds: the game's own code and the
Python give the same tables, and a separate walk through each game reaches
every location. With the levels shuffled a seed takes 1.0 tries on average
and 2 at most (200 are allowed); in the original order, always 1. On average 15
of the 28 progression items are on relic times, 5 of them platinum.
On the GBA a 1-try seed took 6 frames, 0.1 s, on a dark screen.

### Tools

- `tools/ap_config.py show ROM` and `tools/ap_config.py patch ROM OUT [--solo|--ap] [--order ...] [--bosses ...] [--reward ID=ITEM ...] [--display ID=ITEM ...] [--hide-items|--no-hide-items] [--json CONFIG]`: read or write the table.
- `tools/ap_logic.py`, `tools/ap_seed.py`, `tools/ap_seed_test.py`: the in-game seeds' logic compiler, spoilers and checks (above).
- `tools/ApEditor` (C# WPF, .NET 8): edits the mode, the boss thresholds, the level order, the solo rewards and the items shown in Archipelago mode (with a seeded shuffle that has no logic, so a shuffle may not be beatable), loads and saves the same JSON as `ap_config.py`, writes a test ROM (a copy of the built ROM with only the table changed), and can rebuild the decomp in WSL. Build it with `dotnet build tools/ApEditor -c Release`, then run `tools/ApEditor/bin/Release/net8.0-windows/ApEditor.exe` (it finds the decomp folder from where it runs). The rebuild command defaults to `wsl.exe -d Ubuntu -- bash /home/short/build_wsl.sh`; set `AP_EDITOR_BUILD` to change it.

## Building

`make` builds `crashbandicootxs.gba` and `crashbandicootxs.map` in the
tree's root, as for the original (INSTALL.md); `make compare` now says
FAILED, which is expected. The RAM addresses (0x0203FC00 for the tables,
0x0203FF00 for the block) are fixed and do not move with the code.

`dist/crashbandicootxs_archipelago.bps` is the BPS delta from the retail
ROM to this build (`crashbandicootxs_solo_seeds.bps` to its solo-mode copy), made with `tools/make_bps.py` (see
`docs/ap_integration.md`, "Patching a retail ROM").

`tools/ap_boottest.py` boots the ROM in mGBA (its GDB stub) and checks
the block, the boss gate, a local crystal, solo mode with a changed
level order, the items shown on the level select and by a pickup, and a
seed entered, saved and loaded, a client's writes and both goals
(`--script block|gate|boss|crystal|solo|display|seed|client|goal|megamix`).

## Files

- `engine/include/game/archipelago/ap_state.h`, `engine/src/game/archipelago/ap_state.cpp`: the block, the solo rewards, the level order.
- `engine/src/game/archipelago/ap_seed.cpp`, `games/xs/data/ap_logic.json`, `tools/ap_logic.py`: the seed generator and its rules.
- `engine/include/game/ui/seed_screen.hpp`, `engine/src/game/ui/seed_screen.cpp`, `seed_pictures.cpp`: the seed screen and the seed's pictures.
- `engine/src/game/ui/pause_menu*.cpp`: the pause menu's seed page.
- `engine/src/game/archipelago/ap_config.cpp`: the configuration table's defaults.
- `engine/include/game/archipelago/ap_display.hpp`, `engine/src/game/archipelago/ap_display.cpp`: the item each location is shown as, and its art, sparkle, sound and text.
- `games/xs/graphics/sprites/bank56_archipelago/`: the Archipelago icon (animation 1 is laid out for the level select's half size).
- `engine/src/game/objects/spawn_gems.cpp`, `spawn_pickups.cpp`, `engine/src/game/entities/sprite.cpp`, `engine/src/game/crash/player_update.cpp`: the pickups' art, touch area, sparkle and sound.
- `engine/src/game/ui/power_dialog.cpp`, `power_dialog_draw.cpp`: the screen after a boss.
- `engine/src/game/ui/level_select_pages.cpp`: the level select's icons.
- `games/xs/ldscript.txt`: links the new files at the end of the ROM section.
- `engine/src/game/ui/level_select_entry.cpp`, `level_select.cpp`: the level order.
- `tools/ap_locations.py`, `tools/ap_config.py`, `tools/ApEditor/`, `tools/ap_boottest.py`, `tools/make_bps.py`: the tools.
- `engine/src/engine/sys/memory.cpp`: the heap leaves the tables and the block out.
- `engine/src/game/level/game_progress.cpp`: the counts.
- `engine/src/game/level/level_state.cpp`, `level_state.hpp`: the powers, the boss bits, the sync on load.
- `engine/src/game/level/game_frame.cpp`: the sync when a level is won, the seed screen on New Game.
- `engine/src/game/level/spawn_markers.cpp`: `ApInit` when the level state is made.
- `packages/crashdata/src/crashdata/levels/__init__.py`: the bosses' "on_clear" tests the local bits.
- `engine/include/game/ui/level_select.hpp`: the boss entries.
- `engine/src/game/objects/spawn_gem_platforms.cpp`: the gem platforms.
- `engine/src/game/ui/pause_menu_collectibles.cpp`, `pause_menu_pages_init.cpp`: the powers and gems pages, the relic total.
- `engine/src/game/bosses/cortex.cpp`, `dingodile.cpp`, `tiny.cpp`: the bosses' reward tests.
- `engine/src/game/ui/save_menu_input.cpp`: `recv` and the seed saved with a slot and loaded with it.

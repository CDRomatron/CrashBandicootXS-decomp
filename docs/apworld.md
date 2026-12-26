# Writing the Archipelago world (apworld)

Start here to write the Archipelago world and client for this ROM. The game's
side is finished: nothing in the ROM needs to change for a normal world. No
world or client exists yet.

| read | for |
|---|---|
| this file | what the world, the patch and the client must do for this game |
| `docs/ap_world_data.json` | the items, locations, logic and addresses as data |
| `docs/ap_integration.md` | every ROM and RAM address, and the ids |
| `docs/archipelago.md` | how the changed game works, and why |

Archipelago's side was checked against its `main` branch at `9694ed3`
(2026-12-20; the latest release is 0.6.8). Read its own `docs/world api.md`,
`docs/apworld specification.md`, `docs/tests.md` and
`worlds/_bizhawk/README.md` for the API. `worlds/apquest` is its tutorial
world. `worlds/pokemon_emerald` and `worlds/cvcotm` are GBA worlds with a
BizHawk client and the kind of patch described below. It needs Python 3.12 or
3.13.

## The game in one page

- 20 levels in 4 worlds of 5, and a boss for each world. World 1 is open at
  the start. World N+1 opens when world N's boss is beaten **in this game**.
- A boss shows on its world's page once enough Crystals are **received** (5,
  10, 15, 20 by default). Clearing the levels has no effect on that.
- 112 locations: 20 crystals, 20 crate gems, 4 gem-path gems, 60 relics (3
  times on each level), 4 coloured gems, 4 bosses.
- 112 items: 20 Crystals, 24 Clear Gems, 20 of each relic, 4 coloured gems, 4
  powers. The game has no other item: no traps, no lives, no wumpa. `Nothing`
  (0) can be displayed, and a client can simply ignore such an item.
- The usual goal is to beat Neo Cortex.

## Items and locations

Take them from `ap_world_data.json`. Its `id`s are the **game's** ids: the ones
in the ROM and RAM tables.

**Archipelago ids must be 1 or more, and the game's location ids start at 0.**
Add a constant to the location ids, for example 1000, and take it off again in
the client. The item ids (1-13) can be used as they are.

| item | classification |
|---|---|
| Crystal, the 4 coloured gems, the 4 powers | progression |
| Clear Gem, the 3 relics | filler with the Neo Cortex goal: they only raise counters |
| all of them | progression with the Mega-Mix goal (below) |

There are exactly as many items as locations. To add an item, take out a Clear
Gem or a relic. `get_filler_item_name` can return `Clear Gem` or a relic.

## Logic

One region per world is enough, in a chain:

    Menu -> World 1 -> World 2 -> World 3 -> World 4

- The entrance to world N+1 needs world N's boss beaten. Place a locked event
  (code `None`) for each boss next to its location: the *item* at the boss's
  location can be anything, so it can't stand for the win.
- A boss's location and event need `Crystal` × that boss's threshold, and the
  boss's `requires`.
- Any other location needs its `requires`. In the JSON it is a list of
  alternatives, each a list of items that are all needed. `[[]]` is nothing.
- **A relic also needs its level's crystal location** (`requires_location`):
  the time trial's stopwatch only appears once that crystal has been collected
  and the level won. Today each relic's rule already includes its crystal's,
  and `tools/ap_world_data.py` stops with an error if that ever changes, so no
  extra rule is needed.
- With shuffled levels, a location is in the world of the **slot** its level is
  on, not in `region_world`. Its `requires` stay with the level. Bosses don't
  move.

The rules are the project owner's own list. Their source is
`games/xs/data/ap_logic.json`; don't change them in the world alone.
`logic_id` in the data is the number the ROM has at `0x0203FF3E`, so a test or
the client can check that both have the same rules.

`reachability_examples` gives the number of locations reached with some sets
of items, in the original order with the default thresholds. They are for unit
tests:

| with | locations | Neo Cortex |
|---|---:|---|
| nothing | 21 | |
| 5 Crystals | 42 | |
| 10 Crystals | 58 | |
| 15 or 20 Crystals | 69 | |
| 20 Crystals, Double Jump | 89 | yes |
| 20 Crystals, all 4 powers | 106 | yes |
| everything | 112 | yes |

### Goals

| goal | sent when | the world's condition |
|---|---|---|
| Neo Cortex | `locations[23]` bit 6 | Neo Cortex's event |
| Mega-Mix (optional) | `locations[24]` bit 6 | Neo Cortex's event and **every item** |

Mega-Mix follows a win against Neo Cortex only when the completion is 100%,
which counts received items: 20 Crystals, 28 gems, 4 powers and 60 relics.
With that goal every item is progression, so no location can be excluded. If
Neo Cortex was beaten earlier, beat him again with everything. Mega-Mix has no
location of its own.

### Options that the ROM supports

| option | how |
|---|---|
| goal | the client only |
| boss crystals, 4 numbers, 0-20 | `bossCrystals`; keep them in ascending order |
| shuffled levels | `levelOrder`, a permutation of 0-19 |
| hide items until checked | bit 1 of the flags |
| what relics may hold | the world only: `LocationProgressType.EXCLUDED` |

The owner wants relics to be able to hold required items, so that is the
default. An option to exclude platinum relics, or all relics, is easy with the
Neo Cortex goal: there are 84 filler items and 60 relics. The sapphire, gold
and platinum times are in the JSON, in tenths of a second.

**Shuffled levels need one limit.** Five levels need Double Jump for nearly
everything: ids 11, 13, 15, 18 and 19. If several land in World 1, too little
is open at the start and Archipelago's fill sometimes fails. Shuffle again
until World 1 has at most one of them. Failed fills, single player:

| of those levels in World 1 | relics may hold anything | all relics excluded |
|---|---|---|
| any number | 1 in 6000 | 22 in 2400 |
| at most 2 | 0 in 6000 | 6 in 3600 |
| at most 1 | 0 in 3000 | 0 in 2400 |

In the original order there were none in 300 fills of either kind.

Not supported by the ROM:

- **DeathLink.** No fixed address tells of a death or causes one. It would need
  a change to the game (bytes `0x0203FF15`-`17` are reserved and could be used).
- Messages in the game. The client's window has to show who sent what.
- Marking a location as checked from outside (`!collect`, another player's
  release). It stays in the game, and picking it up again is harmless.
- Traps, and filler with an effect.

## The patch

An Archipelago host makes the patch without having the ROM. The player's
computer applies it to their own copy.

| | |
|---|---|
| base ROM | Crash Bandicoot XS (**Europe**), 8 388 608 bytes, header title `CRASH`, code `ACQP` |
| MD5 | `b282e479e10aea057e762de7b9d4ca4b` |
| SHA-1 | `bdd061e1b5187c0528928ec0ddb6886b1de16970` |
| base patch | `dist/crashbandicootxs_archipelago.bsdiff4` (32 KiB) |
| result, before the seed's bytes | MD5 `333c26a57b5a4e61b0383a58858ce8ab`, SHA-1 `fb786972a650f34760304aa20af5434a3b277eea` |

The US release (The Huge Adventure) is another ROM, and the patch does not fit
it. Never put a ROM in the world.

Archipelago has no BPS support, so use the `.bsdiff4` file in the world's data
folder and not the `.bps`. `dist/` is not in git: take the file from the
owner's folder, or make it again after `make`, with Archipelago's `bsdiff4`
package:

```
python -c "import bsdiff4; bsdiff4.file_diff('retail.gba', 'crashbandicootxs.gba', 'dist/crashbandicootxs_archipelago.bsdiff4')"
```

The class is the usual one:

```python
class CrashXSPatch(APProcedurePatch, APTokenMixin):
    game = "..."
    hash = "b282e479e10aea057e762de7b9d4ca4b"
    patch_file_ending = ".apcrashxs"
    result_file_ending = ".gba"
    procedure = [("apply_bsdiff4", ["base_patch.bsdiff4"]),
                 ("apply_tokens", ["token_data.bin"])]
```

`generate_output` then writes these tokens. `T` = `0x7E7BDC` **for this base patch**.
The host can't search the ROM for it, so keep `T` as a constant beside the base
patch and change both together.

| offset | bytes | |
|---|---:|---|
| `T + 0x09` | 1 | `0x00`, or `0x02` to hide items. Never bit 0: that is solo mode |
| `T + 0x0C` | 4 | the boss thresholds |
| `T + 0x10` | 20 | the level on each slot |
| `T + 0x12C + id` | 1 each | for each of the 112 locations, what it looks like: the item id if the item is this player's own, else `14` |
| `0x7FFF00` | 64 | the slot name, UTF-8, padded with zeros |
| `0x7FFF40` | 32 | the seed name, padded with zeros |

The last two are a suggestion: the game doesn't read them. The ROM is unused
(`FF`) from `0x7E87F8` to its end. They let the client connect without asking for
the slot name (`set_auth`) and refuse a room of another seed.

Leave `rewards` (`T + 0x24`) alone; it is for solo mode.

`get_source_data` should check the MD5 of the player's file: the patch classes
don't do it themselves.

## The client

Use Archipelago's BizHawk client: `system = "GBA"`, and the domains `ROM` (file
offsets) and `EWRAM` (bus address − `0x02000000`). Import the client module in
the world's `__init__.py`, or it is never registered. `patch_suffix` is the
patch's file ending.

**`validate_rom`**: the header is the same as the original game's, so it is not
enough. Check that the `ROM` domain is 0x800000 bytes, that `T` holds
`CXSAPCFG` with version `02`, and that bit 0 of `T + 0x09` is clear. Set
`items_handling = 0b111`: the client writes totals, so it needs every item, own
items and starting inventory included.

**`game_watcher`**, each time:

1. Read 0x40 bytes at `EWRAM` `0x3FF00` in **one** read, so that all of it is
   from the same frame.
2. Stop here if the magic isn't `CXSAP01\0`, or status bit 1 (in game) is
   clear, or the client isn't connected to its slot.
3. See whose save this is (below). Stop if it is another multiworld's.
4. Send the checks: every location whose `check` bit is set and that the server
   doesn't have yet. The bits stay set, so checks made while disconnected are
   sent later without extra work.
5. Send `CLIENT_GOAL` when the goal's bit is set.
6. Work out the 6 item bytes from `ctx.items_received`, and write them with
   `receivedIndex` if they differ from what was read. Use `guarded_write`, with
   the 8 magic bytes and the 8 `recv` bytes just read as guards: a save loaded
   in between then stops the write.

Any item can arrive any number of times. Counts must stop at 255, and a second
power or coloured gem changes nothing:

```python
def recv_bytes(tag, item_ids):
    counts = [min(item_ids.count(i), 255) for i in range(1, 6)]
    bits = 0
    for i in item_ids:
        if 6 <= i <= 13:
            bits |= 1 << (i - 6)
    return struct.pack("<H6B", tag, *counts, bits)   # 8 bytes at EWRAM 0x3FF0C
```

### Whose save is it?

A save slot doesn't say which multiworld it belongs to. Loading an old one would
send its checks to the wrong room. `receivedIndex` solves it. The client writes
totals and needs no index, and the game saves these 2 bytes with the slot.
Store a tag there, never 0, such as
`1 + zlib.crc32(f"{seed_name}/{slot}".encode()) % 0xFFFF`.

| the tag in RAM | any location bit set? | then |
|---|---|---|
| this room's | | carry on |
| 0 | | carry on, and write the tag. It is a new game, or one saved before the client connected |
| another | no | carry on, and write the tag. New Game doesn't clear `recv` |
| another | yes | another multiworld's save: send nothing, write nothing, tell the player |

"Any location bit" is `locations[0..24]` and bits 0-3 of `localFlags`.

### What the player notices

- A power works as soon as it is written. A coloured gem's platform and a boss
  on the level select appear once that room or page is loaded again.
- Progress is kept only when the player saves from the level select's menu
  (START). A game reset without saving loses its bosses and open worlds, though
  the server keeps the checks. Say so in the setup guide.
- A check counts when the level is **won**, not when the item is touched.
- Losing or quitting the Mega-Mix fight loses that Neo Cortex win from the save
  (the check has already been sent). If it was the first win, he has to be
  beaten again.
- An Archipelago ROM never shows the seed screen, and refuses solo-seed saves.

## Files a world needs

`archipelago.json` with at least `game`, plus `minimum_ap_version`,
`world_version` and `authors`; `__init__.py`; the base patch as package data
(read it with `pkgutil.get_data`, since an apworld is a zip); a game info page
`docs/en_<game name>.md`; a setup guide; a `test` package. The settings need a
`UserFilePath` for the ROM with the MD5 above. All names are lower case, and
imports inside the world are relative.

## For the owner to decide

- The game's name in Archipelago, for example "Crash Bandicoot XS" (Europe's
  title, and the ROM's) or "Crash Bandicoot: The Huge Adventure" (the US
  one). It can't change later without breaking players' files.
- Which options to offer first, and whether the Mega-Mix goal is one.
- Whether DeathLink is worth a change to the ROM.

## What has been checked

- In mGBA, with `tools/ap_boottest.py` playing the client (`client`, `goal`,
  `megamix`): tables and items written before the title screen are used and
  survive New Game; loading a save brings back its items, tag and locations
  and leaves the tables alone; both goal bits are set, and stay set after the
  credits. `docs/ap_integration.md`, section 11, lists the older tests.
- The patch: Archipelago's own `APProcedurePatch`, with the procedure above,
  turned the retail ROM into this build plus the tokens, and no other byte
  differed.
- The logic above: a throwaway world made from this file and the JSON passed
  Archipelago's own world tests, gave every number in
  `reachability_examples`, and filled as in the table under "Options". It was
  only a check and isn't kept.
- `ap_world_data.json` comes from the game's own level data and logic. Run
  `python3 tools/ap_world_data.py --check` to see that it is up to date.

Not checked:

- Anything in BizHawk. All tests ran in mGBA. Check first that the domains are
  named as above and that the save (EEPROM, 512 bytes) survives closing the
  emulator.
- The tag scheme and the watcher as a whole. They follow from the game's code
  and the tests above, but no client has run them.

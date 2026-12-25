# Crash Bandicoot XS Archipelago: integration spec

This is the hand-off spec for a project that drives this ROM: a
standalone randomizer, which patches ROM bytes, or an Archipelago world
and client, which patch the ROM and then read and write RAM while the
game runs. It lists every address and value such a project needs. The
design behind it is in `docs/archipelago.md`. To write the Archipelago world and
client, start with `docs/apworld.md`, which uses the addresses given here.

Address summary (all fixed, except `T`):

| where | address | size | what |
|---|---|---:|---|
| ROM | `T`, found by its magic (section 1) | 0x234 | the configuration table: the mode, and the tables' initial values (section 2) |
| RAM | `0x0203FC00` | 0x234 | the tables in use, a copy of the ROM's made at boot (section 3) |
| RAM | `0x0203FF00` | 0x40 | the shared block: received items, checked locations, the seed (section 4) |
| EEPROM | `0x1C0` | 0x34 | per save slot: the received items and the seed (section 4) |

All multi-byte values are little-endian. "ROM offset" means a byte offset
into the `.gba` file. The GBA maps the ROM at `0x08000000`, so a ROM offset
`o` is the bus address `0x08000000 + o`.

## 1. The base ROM

The ROM to patch is the one this branch builds (`make` writes
`crashbandicootxs.gba`, 8 MiB). It is **not** the retail ROM: the
archipelago code and tables exist only in this build.

Build these values come from (2026-12-24, branch `archipelago`, table
version 2):

| | |
|---|---|
| file size | 8 388 608 bytes (0x800000) |
| SHA-1 | `1bd101581e356d59926abfa824716f2ad26e79bf` |
| `gApConfig` ROM offset | `0x7E7BDC` (bus `0x087E7BDC`) |

**The config table's offset moves whenever the game code changes.** Do
not hard-code it. Find it instead:

1. Search the ROM for the 8 bytes `43 58 53 41 50 43 46 47` (ASCII
   `CXSAPCFG`). There is exactly one match: that offset is the table.
2. Check that the byte at table + 0x08 is `02` (the table version). Refuse
   any other version. (Version 1, from before the display table, was 0x12C
   bytes and had no `display` field.)

`tools/ap_config.py` and `tools/ApEditor` both locate the table this way.

### Patching a retail ROM (the BPS delta)

To use this build without building it, apply the BPS patch
`dist/crashbandicootxs_archipelago.bps` to a retail ROM. Any BPS patcher
works: Floating IPS, Rom Patcher JS, mGBA's `-p`, or
`tools/make_bps.py apply`. The patch checks both ROMs, so a wrong input
is refused.

| | input (retail, Europe) | output (this build) |
|---|---|---|
| SHA-1 | `bdd061e1b5187c0528928ec0ddb6886b1de16970` | `1bd101581e356d59926abfa824716f2ad26e79bf` |
| CRC32 | `CCFD654F` | `D0B1B69F` |
| size | 8 388 608 | 8 388 608 |

```
python3 tools/make_bps.py apply retail.gba dist/crashbandicootxs_archipelago.bps out.gba
```

`dist/crashbandicootxs_solo_seeds.bps` makes the solo-mode ROM instead, for
playing in-game seeds (section 8). It differs in one byte, `T + 0x09` = `01`:
SHA-1 `e0796776d9badda719958ad78c73f9a50649d114`, CRC32 `D5C16EC5`.

The output of the first patch is the Archipelago-mode ROM with the default table. A
randomizer then writes its table into that output, as in section 2. An
Archipelago world does the same from a `bsdiff4` patch, the format that
Archipelago supports: see `docs/apworld.md`, "The patch".

To remake the patch after a code change, build the original from the
commit before the Archipelago changes. The decomp rebuilds the retail ROM
byte for byte, and `make compare` checks it. Then diff:

```
git worktree add --detach ../xs_orig dafa1ae0^      # the upstream commit
make -C ../xs_orig compare                          # crashbandicootxs.gba: OK
make                                                # this build
python3 tools/make_bps.py create ../xs_orig/crashbandicootxs.gba crashbandicootxs.gba dist/crashbandicootxs_archipelago.bps
```

`create` applies its patch again to check it before writing. The patch
is about 143 KiB: the new code shifts most of the ROM, and BPS stores
moved data as copies from the original.
The map file (`crashbandicootxs.map`, symbol `gApConfig`) gives the same
address. Writing the table does not change the cartridge header, so no
header checksum needs fixing.

## 2. ROM: the configuration table (`gApConfig`)

The game copies this table to RAM at boot and plays by the copy (section
3). Only the mode, bit 0 of the flags, is always read from the ROM.

Size 0x234 bytes. Offsets are from the start of the table (`T`).

| offset | size | field | values |
|---:|---:|---|---|
| 0x00 | 8 | magic | `CXSAPCFG`; never change it |
| 0x08 | 1 | version | `0x02`; never change it |
| 0x09 | 1 | flags | bit 0: `1` = **solo**, `0` = **Archipelago** (default). Bit 1: `1` = the level select **hides** what a location holds until it is checked (it shows the original icon), `0` = always shown (default). Bits 2-7: keep `0`. |
| 0x0A | 2 | reserved | keep `00 00` |
| 0x0C | 4 | bossCrystals[4] | the **received** crystals needed to show each world's boss on the level select: worlds 1-4. Default `05 0A 0F 14` (5, 10, 15, 20). |
| 0x10 | 20 | levelOrder[20] | the level id (0-19) shown on each level-select slot. Slot = (world - 1) × 5 + (entry - 1), so world 1 is bytes 0x10-0x14, world 2 is 0x15-0x19, and so on. Must be a permutation of 0-19. Default `00 01 02 … 13` (0-19). |
| 0x24 | 264 | rewards[264] | **solo mode only**: the item id each location gives; index = location id (section 5). Ignored in Archipelago mode. |
| 0x12C | 264 | display[264] | **Archipelago mode only**: the item id each location is *shown as*; index = location id. It only changes what the player sees. Ids as for `rewards`, plus `14` = another player's item. Ignored in solo mode, which shows `rewards`. |

So for location id `L`, the reward byte is `T + 0x24 + L` and the display
byte is `T + 0x12C + L`.

### What a standalone (solo) randomizer writes

1. `T + 0x09`: set bit 0 (write `0x01`, or `0x03` to also hide the items
   on the level select).
2. `T + 0x24 + L` for each location `L` in section 5: the item id it
   should give (section 6). Bytes that aren't listed locations are never
   read, so their values don't matter. (The unmodified table holds Clear
   Gem in the gem-path byte, bit 2, of the 16 levels without a gem path:
   ids 2, 10, 26, 34, 50, 66, 74, 82, 98, 106, 114, 122, 130, 138, 146,
   154. Zeroing them is fine.)
3. Optional: `T + 0x10 … T + 0x23` for a level order, and
   `T + 0x0C … T + 0x0F` for the boss thresholds.

The game does the rest: when a level is won or a save is loaded, it
recomputes what the player has from every location checked so far and
the reward table, and writes it to the received block (section 4). An
item is never given twice. The same table decides what each location looks
like, so nothing else is needed for the art.

A solo ROM opens the **seed screen** on New Game (section 8). A and START
there play the seed shown and replace the patched rewards, level order and
boss thresholds. **R ("play without a seed") plays the patched table.** Tell
the players of a pre-patched solo ROM to press R.

### What an Archipelago patch writes

1. `T + 0x09`: leave it at `0x00`, or write `0x02` to hide the items on the
   level select.
2. `T + 0x12C + L` for each location `L` in section 5: the item it holds,
   as an id from section 6 if it is one of this player's own items, or
   `14` if it belongs to another player. If this is skipped, every
   location looks as in the original game.
3. Optional: the level order and the boss thresholds, as above.

`rewards` is not used.

### Where the player sees the item

| location | shown as its item |
|---|---|
| crystal, crate gem, gem-path gem, coloured gem | the pickup in the level (with a matching sparkle and sound), and its icon on the level select |
| relics | an icon on the level select only: there is no relic object in the levels |
| bosses | the tile the boss drops (Dingodile, Tiny, Neo Cortex) and the screen after the fight |

The vehicle levels (Rocket Racket, Blimp Bonanza, No-fly Zone) give their
crystal on winning, without a pickup, so it shows only on the level
select. On the level select the upper row holds what is still to be
checked and the lower row what has been. An item of `0` (nothing) shows as
a wumpa fruit. The game's text for these items is English in every
language, except the four powers'.

### Rules for the level order

- Only the 20 numbered levels move. The four bosses always stay on their
  own world's page: beating world N's boss (locally) opens world N+1,
  exactly as in the original game.
- A slot holding a value above 19 shows its own original level.
- The cursor starts on the slot of the last level played. If that slot's
  page isn't open yet, the cursor goes to the first entry of the last open
  page instead.

## 3. RAM: the tables in use

At boot the game copies the 0x234 bytes of `gApConfig` to bus address
**`0x0203FC00`** (BizHawk: `EWRAM` offset `0x3FC00`). The layout is the same,
magic included. Every read of the level order, boss thresholds, rewards,
display items and hide flag uses this copy, so a write to it takes effect
without patching the ROM.

| address | size | field |
|---|---:|---|
| `0x0203FC00` | 8 | magic, `CXSAPCFG` |
| `0x0203FC08` | 1 | version, `0x02` |
| `0x0203FC09` | 1 | flags: bit 1 (hide items) is used. Bit 0 (solo) is **ignored here**: the mode comes from the ROM, `T + 0x09` |
| `0x0203FC0C` | 4 | bossCrystals[4] |
| `0x0203FC10` | 20 | levelOrder[20] |
| `0x0203FC24` | 264 | rewards[264]: location `L` is at `0x0203FC24 + L` |
| `0x0203FD2C` | 264 | display[264]: location `L` is at `0x0203FD2C + L` |

Values and rules are those of section 2.

**Archipelago mode**: a client may write `bossCrystals`, `levelOrder`,
`display` and the hide flag here instead of patching them into the ROM.

- Write once the shared block's magic is there (section 4): the game makes
  the copy just before it writes the magic.
- Write again after every reset. The tables are not in the save, and the
  game never changes them in this mode, not on New Game or on loading.
- Write before the level select or a level opens. What is already on the
  screen keeps its old look until it is drawn anew.

**Solo mode**: the game owns the tables. New Game and loading a save set
them from the ROM or from a seed, so don't write here.

## 4. RAM: the shared block (Archipelago client)

The block is the top 0x100 bytes of EWRAM, at bus address **`0x0203FF00`**
(in BizHawk: the `EWRAM` domain, offset `0x3FF00`; in mGBA scripting: bus
address `0x0203FF00`). The address is fixed and does not move with code
changes. The defined part is 0x40 bytes; the rest of the 0x100 is
reserved.

| address | size | field | written by | meaning |
|---|---:|---|---|---|
| `0x0203FF00` | 8 | magic | game | `43 58 53 41 50 30 31 00` (`CXSAP01\0`) once set up |
| `0x0203FF08` | 1 | version | game | `0x02` (`0x01` had no seed fields and no tables in RAM) |
| `0x0203FF09` | 1 | status | game | bit 0: block ready; bit 1: a game was started or a save loaded; bit 2: the ROM is in **solo** mode |
| `0x0203FF0A` | 2 | reserved | | |
| `0x0203FF0C` | 2 | recv.receivedIndex | **client** | free for the client (for example the index of the next item to process); the game only saves and restores it |
| `0x0203FF0E` | 1 | recv.crystals | **client** | crystals received |
| `0x0203FF0F` | 1 | recv.clearGems | **client** | clear gems received |
| `0x0203FF10` | 1 | recv.sapphireRelics | **client** | sapphire relics received |
| `0x0203FF11` | 1 | recv.goldRelics | **client** | gold relics received |
| `0x0203FF12` | 1 | recv.platinumRelics | **client** | platinum relics received |
| `0x0203FF13` | 1 | recv.items | **client** | bit 0 red gem, 1 yellow gem, 2 green gem, 3 blue gem, 4 Turbo Run, 5 Super Body Slam, 6 Tornado Spin, 7 Double Jump |
| `0x0203FF14` | 1 | localFlags | game | the same bits as `recv.items`, for what was done in this game: bits 0-3 are the coloured gem **locations** (section 5) |
| `0x0203FF15` | 3 | reserved | | |
| `0x0203FF18` | 32 | locations[32] | game | one byte per level id (section 7); bits below |
| `0x0203FF38` | 4 | seed | game | solo mode: the seed being played; else 0 |
| `0x0203FF3C` | 1 | seedInfo | game | bit 0: the tables come from `seed`; bit 1: the level order is shuffled too. Always 0 in Archipelago mode |
| `0x0203FF3D` | 1 | seedTries | game | how many tries the generator took |
| `0x0203FF3E` | 2 | logicId | game | the id of the seed logic in this ROM (section 8), in both modes |

`locations[level]` bits (address `0x0203FF18 + level`):

| bit | mask | location |
|---:|---:|---|
| 0 | `0x01` | the crystal |
| 1 | `0x02` | the crate gem (every crate broken) |
| 2 | `0x04` | the gem-path gem (only levels 2, 5, 7, 11) |
| 3 | `0x08` | a time-trial time within the sapphire time |
| 4 | `0x10` | within the gold time |
| 5 | `0x20` | within the platinum time |
| 6 | `0x40` | the level was won (for a boss: beaten) |
| 7 | `0x80` | unused |

### What the received values control

| value | effect in the game |
|---|---|
| `recv.crystals` | world N's boss entry shows once it is ≥ `bossCrystals[N]`; the X/20 crystal counts; completion % |
| `recv.clearGems` + `recv.items` bits 0-3 | the gem counts (X/28); completion % |
| the three relic counts | the relic counts (X/60 in total); completion % |
| `recv.items` bits 0-3 | the coloured gem platforms (the gem paths) and the pause menu's gem page |
| `recv.items` bits 4-7 | whether Crash can use each power; the pause menu's power page |

What stays **local** (not affected by the client): whether a crystal or
gem still appears in a level, which level-select icons are in the
"checked" row, and which world
pages are open (world N+1 opens when world N's boss has been beaten in
this game).

### Client protocol

1. **Wait** until the 8 magic bytes read `CXSAP01\0` and `status` bit 0
   is set. The game zeroes the block at boot, so writes made earlier are
   lost.
2. If `status` bit 2 is set, the ROM is in solo mode: **do not write**.
   The game owns `recv`.
3. Wait for `status` bit 1 (a game started or a save loaded) before
   writing items.
4. **Write absolute values, not increments.** From the full list of items
   received so far, compute the 5 counts and the `items` bits and write
   all 6 bytes `0x0203FF0E … 0x0203FF13`. Then keep them in place: on
   every poll, compare those 6 bytes with your values and write again if
   they differ. Loading a save overwrites them with the values saved in
   that slot, and `status` bit 1 stays set once set, so a change in the
   bytes is the only sign of a load. Writing is safe to repeat.
5. **Read checks** by polling `locations[0..24]` and `localFlags` bits
   0-3, and map each set bit to its location id (section 5). Bits only
   ever go from 0 to 1 within a game. Leaving the title screen, for a new
   game or a saved one, clears them all, and so does loading from the level
   select's menu. Loading a save then sets them from that save, which may
   belong to another multiworld: `docs/apworld.md`, "Whose save is it?".
6. **Goal**: Neo Cortex beaten is `locations[23]` bit 6 (`0x0203FF2F`,
   mask `0x40`). The ending runs straight after. Mega-Mix (level 24) only
   follows Neo Cortex when completion is over 99%, so it is an optional
   goal; if you use it, Mega-Mix won is `locations[24]` bit 6
   (`0x0203FF30`, mask `0x40`).

The game saves the 8 `recv` bytes with each save slot and restores them
on load, so a save played offline keeps its items. The save record is the
cartridge EEPROM (0x200 bytes). Its spare bytes, for slot `n` (0-3):

| EEPROM offset | size | what |
|---|---:|---|
| `0x1C0 + n × 8` | 8 | the slot's `recv`, the same layout as `0x0203FF0C`. In a seeded solo slot the first two bytes, `receivedIndex`, are the logic id |
| `0x1E0 + n × 5` | 4 | the slot's seed (little-endian); 0 without one |
| `0x1E4 + n × 5` | 1 | the slot's `seedInfo`; 0 without a seed |

`0x1F4`-`0x1FF` are unused. The whole area is covered by the save's
checksum, so don't edit it in the save file directly.

A slot saved with a seed is refused, with the error sound, by a ROM with
another logic id and by an Archipelago-mode ROM.

In Archipelago mode `recv` is zeroed only at power-on. Starting a new game
in the same session keeps the previous values. The compare-and-rewrite rule in step 4
covers both cases.

## 5. Location ids

Location id = `level × 8 + bit` for the bits of `locations[level]`, and
`256 + bit` for a coloured gem (the bit of `localFlags`). The ROM byte is
`T + 0x24 + id` in `rewards` (the column below) and `T + 0x12C + id` in
`display`. The **default** column is what the unmodified table
gives (the original game's reward). These are the 112 locations that
exist. Any other id in 0-263 is never checked. Bit 6 of a numbered level
(level won) is also set in RAM, but it isn't one of the 112 locations.

| id | `T` + | location | RAM | default item |
|---:|---:|---|---|---|
|0|0x024|Jungle Jam - Crystal|locations[0] bit 0|Crystal|
|1|0x025|Jungle Jam - Crate Gem|locations[0] bit 1|Clear Gem|
|3|0x027|Jungle Jam - Sapphire Relic|locations[0] bit 3|Sapphire Relic|
|4|0x028|Jungle Jam - Gold Relic|locations[0] bit 4|Gold Relic|
|5|0x029|Jungle Jam - Platinum Relic|locations[0] bit 5|Platinum Relic|
|8|0x02C|Shipwrecked - Crystal|locations[1] bit 0|Crystal|
|9|0x02D|Shipwrecked - Crate Gem|locations[1] bit 1|Clear Gem|
|11|0x02F|Shipwrecked - Sapphire Relic|locations[1] bit 3|Sapphire Relic|
|12|0x030|Shipwrecked - Gold Relic|locations[1] bit 4|Gold Relic|
|13|0x031|Shipwrecked - Platinum Relic|locations[1] bit 5|Platinum Relic|
|16|0x034|Temple Of Boom - Crystal|locations[2] bit 0|Crystal|
|17|0x035|Temple Of Boom - Crate Gem|locations[2] bit 1|Clear Gem|
|18|0x036|Temple Of Boom - Gem Path Gem|locations[2] bit 2|Clear Gem|
|19|0x037|Temple Of Boom - Sapphire Relic|locations[2] bit 3|Sapphire Relic|
|20|0x038|Temple Of Boom - Gold Relic|locations[2] bit 4|Gold Relic|
|21|0x039|Temple Of Boom - Platinum Relic|locations[2] bit 5|Platinum Relic|
|24|0x03C|Frostbite Cavern - Crystal|locations[3] bit 0|Crystal|
|25|0x03D|Frostbite Cavern - Crate Gem|locations[3] bit 1|Clear Gem|
|27|0x03F|Frostbite Cavern - Sapphire Relic|locations[3] bit 3|Sapphire Relic|
|28|0x040|Frostbite Cavern - Gold Relic|locations[3] bit 4|Gold Relic|
|29|0x041|Frostbite Cavern - Platinum Relic|locations[3] bit 5|Platinum Relic|
|32|0x044|Just In Slime - Crystal|locations[4] bit 0|Crystal|
|33|0x045|Just In Slime - Crate Gem|locations[4] bit 1|Clear Gem|
|35|0x047|Just In Slime - Sapphire Relic|locations[4] bit 3|Sapphire Relic|
|36|0x048|Just In Slime - Gold Relic|locations[4] bit 4|Gold Relic|
|37|0x049|Just In Slime - Platinum Relic|locations[4] bit 5|Platinum Relic|
|40|0x04C|Snow Crash - Crystal|locations[5] bit 0|Crystal|
|41|0x04D|Snow Crash - Crate Gem|locations[5] bit 1|Clear Gem|
|42|0x04E|Snow Crash - Gem Path Gem|locations[5] bit 2|Clear Gem|
|43|0x04F|Snow Crash - Sapphire Relic|locations[5] bit 3|Sapphire Relic|
|44|0x050|Snow Crash - Gold Relic|locations[5] bit 4|Gold Relic|
|45|0x051|Snow Crash - Platinum Relic|locations[5] bit 5|Platinum Relic|
|48|0x054|Rocket Racket - Crystal|locations[6] bit 0|Crystal|
|49|0x055|Rocket Racket - Crate Gem|locations[6] bit 1|Clear Gem|
|51|0x057|Rocket Racket - Sapphire Relic|locations[6] bit 3|Sapphire Relic|
|52|0x058|Rocket Racket - Gold Relic|locations[6] bit 4|Gold Relic|
|53|0x059|Rocket Racket - Platinum Relic|locations[6] bit 5|Platinum Relic|
|56|0x05C|Just Hangin' - Crystal|locations[7] bit 0|Crystal|
|57|0x05D|Just Hangin' - Crate Gem|locations[7] bit 1|Clear Gem|
|58|0x05E|Just Hangin' - Gem Path Gem|locations[7] bit 2|Clear Gem|
|59|0x05F|Just Hangin' - Sapphire Relic|locations[7] bit 3|Sapphire Relic|
|60|0x060|Just Hangin' - Gold Relic|locations[7] bit 4|Gold Relic|
|61|0x061|Just Hangin' - Platinum Relic|locations[7] bit 5|Platinum Relic|
|64|0x064|Shark Attack - Crystal|locations[8] bit 0|Crystal|
|65|0x065|Shark Attack - Crate Gem|locations[8] bit 1|Clear Gem|
|67|0x067|Shark Attack - Sapphire Relic|locations[8] bit 3|Sapphire Relic|
|68|0x068|Shark Attack - Gold Relic|locations[8] bit 4|Gold Relic|
|69|0x069|Shark Attack - Platinum Relic|locations[8] bit 5|Platinum Relic|
|72|0x06C|Ruined - Crystal|locations[9] bit 0|Crystal|
|73|0x06D|Ruined - Crate Gem|locations[9] bit 1|Clear Gem|
|75|0x06F|Ruined - Sapphire Relic|locations[9] bit 3|Sapphire Relic|
|76|0x070|Ruined - Gold Relic|locations[9] bit 4|Gold Relic|
|77|0x071|Ruined - Platinum Relic|locations[9] bit 5|Platinum Relic|
|80|0x074|Snow Job - Crystal|locations[10] bit 0|Crystal|
|81|0x075|Snow Job - Crate Gem|locations[10] bit 1|Clear Gem|
|83|0x077|Snow Job - Sapphire Relic|locations[10] bit 3|Sapphire Relic|
|84|0x078|Snow Job - Gold Relic|locations[10] bit 4|Gold Relic|
|85|0x079|Snow Job - Platinum Relic|locations[10] bit 5|Platinum Relic|
|88|0x07C|Ace Of Space - Crystal|locations[11] bit 0|Crystal|
|89|0x07D|Ace Of Space - Crate Gem|locations[11] bit 1|Clear Gem|
|90|0x07E|Ace Of Space - Gem Path Gem|locations[11] bit 2|Clear Gem|
|91|0x07F|Ace Of Space - Sapphire Relic|locations[11] bit 3|Sapphire Relic|
|92|0x080|Ace Of Space - Gold Relic|locations[11] bit 4|Gold Relic|
|93|0x081|Ace Of Space - Platinum Relic|locations[11] bit 5|Platinum Relic|
|96|0x084|Sunken City - Crystal|locations[12] bit 0|Crystal|
|97|0x085|Sunken City - Crate Gem|locations[12] bit 1|Clear Gem|
|99|0x087|Sunken City - Sapphire Relic|locations[12] bit 3|Sapphire Relic|
|100|0x088|Sunken City - Gold Relic|locations[12] bit 4|Gold Relic|
|101|0x089|Sunken City - Platinum Relic|locations[12] bit 5|Platinum Relic|
|104|0x08C|Down The Hole - Crystal|locations[13] bit 0|Crystal|
|105|0x08D|Down The Hole - Crate Gem|locations[13] bit 1|Clear Gem|
|107|0x08F|Down The Hole - Sapphire Relic|locations[13] bit 3|Sapphire Relic|
|108|0x090|Down The Hole - Gold Relic|locations[13] bit 4|Gold Relic|
|109|0x091|Down The Hole - Platinum Relic|locations[13] bit 5|Platinum Relic|
|112|0x094|Blimp Bonanza - Crystal|locations[14] bit 0|Crystal|
|113|0x095|Blimp Bonanza - Crate Gem|locations[14] bit 1|Clear Gem|
|115|0x097|Blimp Bonanza - Sapphire Relic|locations[14] bit 3|Sapphire Relic|
|116|0x098|Blimp Bonanza - Gold Relic|locations[14] bit 4|Gold Relic|
|117|0x099|Blimp Bonanza - Platinum Relic|locations[14] bit 5|Platinum Relic|
|120|0x09C|Star To Finish - Crystal|locations[15] bit 0|Crystal|
|121|0x09D|Star To Finish - Crate Gem|locations[15] bit 1|Clear Gem|
|123|0x09F|Star To Finish - Sapphire Relic|locations[15] bit 3|Sapphire Relic|
|124|0x0A0|Star To Finish - Gold Relic|locations[15] bit 4|Gold Relic|
|125|0x0A1|Star To Finish - Platinum Relic|locations[15] bit 5|Platinum Relic|
|128|0x0A4|Air Supply - Crystal|locations[16] bit 0|Crystal|
|129|0x0A5|Air Supply - Crate Gem|locations[16] bit 1|Clear Gem|
|131|0x0A7|Air Supply - Sapphire Relic|locations[16] bit 3|Sapphire Relic|
|132|0x0A8|Air Supply - Gold Relic|locations[16] bit 4|Gold Relic|
|133|0x0A9|Air Supply - Platinum Relic|locations[16] bit 5|Platinum Relic|
|136|0x0AC|No-fly Zone - Crystal|locations[17] bit 0|Crystal|
|137|0x0AD|No-fly Zone - Crate Gem|locations[17] bit 1|Clear Gem|
|139|0x0AF|No-fly Zone - Sapphire Relic|locations[17] bit 3|Sapphire Relic|
|140|0x0B0|No-fly Zone - Gold Relic|locations[17] bit 4|Gold Relic|
|141|0x0B1|No-fly Zone - Platinum Relic|locations[17] bit 5|Platinum Relic|
|144|0x0B4|Drip, Drip, Drip - Crystal|locations[18] bit 0|Crystal|
|145|0x0B5|Drip, Drip, Drip - Crate Gem|locations[18] bit 1|Clear Gem|
|147|0x0B7|Drip, Drip, Drip - Sapphire Relic|locations[18] bit 3|Sapphire Relic|
|148|0x0B8|Drip, Drip, Drip - Gold Relic|locations[18] bit 4|Gold Relic|
|149|0x0B9|Drip, Drip, Drip - Platinum Relic|locations[18] bit 5|Platinum Relic|
|152|0x0BC|Final Countdown - Crystal|locations[19] bit 0|Crystal|
|153|0x0BD|Final Countdown - Crate Gem|locations[19] bit 1|Clear Gem|
|155|0x0BF|Final Countdown - Sapphire Relic|locations[19] bit 3|Sapphire Relic|
|156|0x0C0|Final Countdown - Gold Relic|locations[19] bit 4|Gold Relic|
|157|0x0C1|Final Countdown - Platinum Relic|locations[19] bit 5|Platinum Relic|
|166|0x0CA|Dingodile - Boss Beaten|locations[20] bit 6|Super Body Slam|
|174|0x0D2|N. Gin - Boss Beaten|locations[21] bit 6|Double Jump|
|182|0x0DA|Tiny - Boss Beaten|locations[22] bit 6|Tornado Spin|
|190|0x0E2|Neo Cortex - Boss Beaten|locations[23] bit 6|Turbo Run|
|256|0x124|Star To Finish - Red Gem|localFlags bit 0|Red Gem|
|257|0x125|Final Countdown - Yellow Gem|localFlags bit 1|Yellow Gem|
|258|0x126|Sunken City - Green Gem|localFlags bit 2|Green Gem|
|259|0x127|Ruined - Blue Gem|localFlags bit 3|Blue Gem|

## 6. Item ids (the `rewards` and `display` byte values)

| id | item | | id | item |
|---:|---|---|---:|---|
| 0 | nothing | | 7 | Yellow Gem |
| 1 | Crystal | | 8 | Green Gem |
| 2 | Clear Gem | | 9 | Blue Gem |
| 3 | Sapphire Relic | | 10 | Turbo Run |
| 4 | Gold Relic | | 11 | Super Body Slam |
| 5 | Platinum Relic | | 12 | Tornado Spin |
| 6 | Red Gem | | 13 | Double Jump |

Values 14-255 are ignored (they give nothing) in `rewards`. In `display`, `14` is another player's
item, shown as the Archipelago icon, and 15-255 are shown the same way. A coloured gem or power
item `i` sets `recv.items` bit `i − 6`.

Pool sizes over the 112 locations in the unmodified table: 20 Crystal, 24 Clear Gem, 20 of each
relic, one of each coloured gem and power. That makes 112 items for 112
locations.

## 7. Level ids

`locations[level]` is at `0x0203FF18 + id`. The world is the original one;
with a changed level order, a numbered level sits on whichever slot
`levelOrder` gives it.

| id | level | world | kind |
|---:|---|---|---|
|0|Jungle Jam|1|numbered|
|1|Shipwrecked|1|numbered|
|2|Temple Of Boom|1|numbered|
|3|Frostbite Cavern|1|numbered|
|4|Just In Slime|1|numbered|
|5|Snow Crash|2|numbered|
|6|Rocket Racket|2|numbered|
|7|Just Hangin'|2|numbered|
|8|Shark Attack|2|numbered|
|9|Ruined|2|numbered|
|10|Snow Job|3|numbered|
|11|Ace Of Space|3|numbered|
|12|Sunken City|3|numbered|
|13|Down The Hole|3|numbered|
|14|Blimp Bonanza|3|numbered|
|15|Star To Finish|4|numbered|
|16|Air Supply|4|numbered|
|17|No-fly Zone|4|numbered|
|18|Drip, Drip, Drip|4|numbered|
|19|Final Countdown|4|numbered|
|20|Dingodile|1|boss|
|21|N. Gin|2|boss|
|22|Tiny|3|boss|
|23|Neo Cortex|4|boss|
|24|Mega-mix|-|boss|

Boss powers: beating Dingodile gives Super Body Slam (location 166),
N. Gin Double Jump (174), Tiny Tornado Spin (182), and Neo Cortex Turbo
Run (190). The coloured gems are in Star To Finish (red), Final Countdown
(yellow), Sunken City (green) and Ruined (blue). The Neo Cortex fight
also drops gems, but those don't count as locations.

## 8. In-game seeds (solo mode)

A solo ROM asks for a seed on New Game and makes the tables itself, with no
patching. This never happens in Archipelago mode: the screen is behind the
ROM's flag, `T + 0x09` bit 0, and nothing in RAM can turn it on.

- A seed is 32 bits, shown as eight pictures of 4 bits each, highest first,
  and as 8 hex digits. The pictures, 0-15: crystal, clear gem, red gem,
  yellow gem, green gem, blue gem, sapphire relic, gold relic, platinum
  relic, wumpa fruit, Aku Aku, stopwatch, TNT crate, nitro crate, ? crate,
  arrow crate.
- "Levels: shuffled / original" is part of what identifies a game: the same
  pictures with the other setting are another game.
- The rules come from `games/xs/data/ap_logic.json`, compiled into the ROM.
  Their id, `logicId` (`0944` in this build), is on the seed screen. The
  same seed gives the same game only on ROMs with the same id.
- To get a seed's tables without the game, run `tools/ap_seed.py show SEED`.
  Its `--json` writes the game for `tools/ap_config.py --json`. Another
  implementation must follow `tools/ap_seed.py`'s `Fill` exactly.

`docs/archipelago.md`, "In-game seeds", has the rules and how to change them.

## 9. Logic notes for a randomizer

The full rules per location are in `games/xs/data/ap_logic.json`, with a
table in `docs/archipelago.md`, "The logic". An Archipelago world can use
them as they are. These notes come from the game's code:

- World N+1's page opens when world N's boss is beaten (locally). A
  world's boss shows when the received crystals reach `bossCrystals[N]`.
  Received crystals and local boss wins together gate progression.
- Each gem path is opened by its coloured gem **item** (`recv.items`):
  red for Temple Of Boom (level 2), blue for Snow Crash (5), green for
  Just Hangin' (7), yellow for Ace Of Space (11). The gem-path gems
  (locations 18, 42, 58, 90) need that item.
- Powers come only from `recv.items`. A location that needs a power
  needs that item, not the boss.
- Relic tiers nest: a platinum time also checks gold and sapphire.
- A level's relics need its crystal first: the time trial's stopwatch only
  appears once the crystal is in the committed progress
  (`Stopwatch::Spawn`, `IsCrystalSaved`).

## 10. Tools in this repository

- `tools/ap_config.py show ROM` prints the table. `tools/ap_config.py
  patch ROM OUT [--solo|--ap] [--order a,b,…] [--bosses a,b,c,d]
  [--reward ID=ITEM …] [--display ID=ITEM …] [--hide-items|--no-hide-items]
  [--json FILE]` writes it. In a JSON file, `rewards` and `display` are
  whole tables: an id left out is `0`, nothing.
- `tools/ap_locations.py [OUT]` writes `ap_locations.json`: the levels and
  the 112 locations, with ids, names and default items, as data.
- `tools/ap_world_data.py [--check]` writes `docs/ap_world_data.json`: the
  items, locations, rules, addresses and relic times for an Archipelago
  world. Run it again after a change to the logic or the levels.
- `tools/ap_logic.py --check` checks `games/xs/data/ap_logic.json`; the
  build runs it with `--header`.
- `tools/ap_seed.py show SEED [--original-levels] [--json OUT]` prints a
  seed's spoiler; `tools/ap_seed.py check COUNT` checks that seeds can be
  finished.
- `tools/ap_seed_test.py [COUNT]` compiles the game's generator for the PC
  and compares it with `ap_seed.py`.
- `tools/ApEditor`: a WPF editor for the same table, which writes test
  ROMs.

## 11. Verification status

Checked in mGBA with `tools/ap_boottest.py`:

- The block's magic, version, logic id and status are set at boot, the
  tables at `0x0203FC00` equal the ROM's, and Archipelago mode goes from
  New Game to the level select with no seed.
- In-game seeds. A seed entered on the seed screen gives the tables that
  `tools/ap_seed.py` gives. Saved to a slot and loaded again after wiping
  the RAM, it gives the same tables, seed, boss location and item. The slot
  is refused with another logic id.
- A local crystal sets its location bit and gives no received crystal.
- World 1's boss stays hidden with its five levels cleared locally and 0
  or 4 crystals received, and shows with 5.
- Dingodile's location (`locations[20]` bit 6) and local power bit are set
  after the win, and the power is not received. The test forces the win
  rather than fighting.
- The display table: five locations of Jungle Jam holding other items show
  their art on the level select, and its crystal pickup looks like the
  item, in the right palette, and still checks the crystal location.
- Solo mode with a changed reward gives the reward item (location 56 →
  Double Jump set `recv.items` bit 7).
- The level order. With slots 0 and 7 swapped, a new game's first entry
  starts Just Hangin' (only `locations[7]` changed, and Jungle Jam's
  byte stayed 0).
- A client's writes in Archipelago mode. Boss thresholds and a level order
  written at `0x0203FC00` before the title are used on the level select. The
  `recv` bytes written then survive New Game. Loading a save brings back its
  8 `recv` bytes and its locations, and leaves the tables as written.
- Both goals. Neo Cortex beaten sets `locations[23]` bit 6, which is still set
  at the level select after the credits. With every item received, Mega-Mix
  follows and sets `locations[24]` bit 6 too. The tests force the wins.
- The BPS patch. Applied by mGBA's own patcher (`-p`) to the original ROM,
  it matches this build in every sampled span, including all of the new
  code and the table.

Checked by eye on the PC port (the same game code): the items in several
levels, among them Final Countdown, whose 16 sprite palettes are all in
use; all 20 levels' icons on the level select; the hide flag; and
Dingodile's tile and screen after a fight won by replayed input.

Not yet checked:

- The tiles Tiny and Neo Cortex drop, and N. Gin's screen after the fight.
  They use the same code as Dingodile's.
- The pickup sounds, by ear.
- A cartridge save carried over a power cycle with a seed in it: the test
  saves, reads the EEPROM back and loads in one session.

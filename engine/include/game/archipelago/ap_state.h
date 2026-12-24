#ifndef GUARD_AP_STATE_H
#define GUARD_AP_STATE_H

/*
 * Archipelago support: the RAM block shared with the Archipelago client.
 *
 * The game's own progress block (GameProgress, game_progress.hpp) keeps
 * recording what the player picks up *in this game*: the crystal, gem and
 * best-time bits of each level, the coloured gems and the bosses beaten
 * (the power bits). Those are the Archipelago *locations*: they still
 * drive what the level select shows as collected and what is no longer
 * spawned when a level is entered again.
 *
 * What the player *has* - the Archipelago *items*, sent by any game of the
 * multiworld - is this block's received half, written only by the client
 * through emulator RAM writes. Everything that counts progress or gates
 * play reads it instead of GameProgress:
 *
 *   - the X/20 totals of the pause menu and the save menu, and the
 *     completion percentage (GameProgress::Count*, GetCompletionPercent);
 *   - the boss entries of the level select (LevelSelect::PlaceItems):
 *     world w's boss shows once `crystals` reaches gApBossCrystals[w];
 *   - the powers (LevelState::HasTurboRun, ...) and the coloured gem
 *     platforms (Platform::SpawnGem*), and the pause menu's powers and gems
 *     pages.
 *
 * The block lives at a fixed address, the top AP_STATE_SIZE bytes of
 * EWRAM, which the heap leaves out (mem_heap_init). See
 * docs/archipelago.md for the client's side.
 *
 * Layout (offsets from AP_STATE_ADDR, 0x0203FF00 on the GBA):
 *
 *   0x00 magic[8]        "CXSAP01\0" once the game has set the block up
 *   0x08 version         AP_STATE_VERSION
 *   0x09 status          AP_STATUS_*, game-written
 *   0x0A (reserved, 2 bytes)
 *  -- received: written by the client, read by the game --
 *   0x0C receivedIndex   u16, client-owned bookkeeping (e.g. the index of
 *                        the next item to receive); the game only saves
 *                        it with the slot and restores it on load
 *   0x0E crystals        0-255
 *   0x0F clearGems       0-255 (crate gems and gem-path gems)
 *   0x10 sapphireRelics
 *   0x11 goldRelics
 *   0x12 platinumRelics
 *   0x13 items           PROGRESS_FLAG_* (constants/progress_flags.h):
 *                        bits 0-3 red/yellow/green/blue gem,
 *                        bits 4-7 turbo run/super body slam/
 *                        tornado spin/double jump
 *  -- checked: written by the game, read by the client --
 *   0x14 localFlags      the progress block's flags byte: the coloured
 *                        gems picked up (bits 0-3) and the bosses beaten
 *                        (bits 4-7, the boss's power bit)
 *   0x15 (reserved, 3 bytes)
 *   0x18 locations[32]   one byte per level id (constants/levels.h),
 *                        AP_LOC_*
 *  -- the seed: written by the game (solo mode only; zero otherwise) --
 *   0x38 seed            u32, the seed of the game being played
 *   0x3C seedInfo        AP_SEED_*: whether the tables come from `seed`
 *   0x3D seedTries       how many tries the generator took
 *   0x3E logicId         u16, the logic the ROM was built with
 *                        (AP_LOGIC_ID: a checksum of ap_logic.json's rules)
 *   0x40 end of the defined part
 *
 * Under it, at AP_TABLE_ADDR (0x0203FC00), are the tables in use: a copy of
 * the ROM's gApConfig, made at boot (gApTable, below).
 */

#include "core.h"
#include "constants/levels.h"
#include "constants/progress_flags.h"

#define AP_STATE_SIZE 0x100
#define AP_STATE_ADDR (EWRAM_START + EWRAM_SIZE - AP_STATE_SIZE)

/* The tables in use, and all that the heap leaves out for both. */
#define AP_RESERVED_SIZE 0x400
#define AP_TABLE_ADDR (EWRAM_START + EWRAM_SIZE - AP_RESERVED_SIZE)

#define AP_STATE_VERSION 2
#define AP_LOCATION_SLOTS 32

/* status */
#define AP_STATUS_READY (1 << 0)   // the block is set up (the magic too)
#define AP_STATUS_IN_GAME (1 << 1) // a game was started or loaded
#define AP_STATUS_SOLO (1 << 2)    // the ROM is in solo mode (gApConfig)

/* seedInfo, and the save's byte (ApStoreSlot) */
#define AP_SEED_ACTIVE (1 << 0)         // the tables were made from `seed`
#define AP_SEED_SHUFFLE_LEVELS (1 << 1) // the level order is shuffled too

/* locations[level] */
#define AP_LOC_CRYSTAL (1 << 0)       // the level's crystal (LEVEL_FLAG_CRYSTAL)
#define AP_LOC_CRATE_GEM (1 << 1)     // the clear gem for every crate
#define AP_LOC_GEM_PATH_GEM (1 << 2)  // the clear gem of the gem path
#define AP_LOC_SAPPHIRE (1 << 3)      // a time within the level's sapphire time
#define AP_LOC_GOLD (1 << 4)          // ... gold time (implies sapphire)
#define AP_LOC_PLATINUM (1 << 5)      // ... platinum time (implies gold)
#define AP_LOC_CLEARED (1 << 6)       // the level was won (bosses: beaten)

/* agbcc aligns every struct to 4 bytes, so the layout keeps each struct
 * at a multiple of 4. */
struct ApReceived {
    u16 receivedIndex;  // 0x0C
    u8 crystals;        // 0x0E
    u8 clearGems;       // 0x0F
    u8 sapphireRelics;  // 0x10
    u8 goldRelics;      // 0x11
    u8 platinumRelics;  // 0x12
    u8 items;           // 0x13 PROGRESS_FLAG_*
};

struct ApState {
    char magic[8];             // 0x00
    u8 version;                // 0x08
    u8 status;                 // 0x09
    u8 reserved_0a[2];         // 0x0A
    struct ApReceived recv;    // 0x0C
    u8 localFlags;             // 0x14
    u8 reserved_15[3];         // 0x15
    u8 locations[AP_LOCATION_SLOTS]; // 0x18
    u32 seed;                  // 0x38
    u8 seedInfo;               // 0x3C AP_SEED_*
    u8 seedTries;              // 0x3D
    u16 logicId;               // 0x3E
};

COMPILE_TIME_ASSERT(ap_state_h, sizeof(struct ApReceived) == 8);
COMPILE_TIME_ASSERT(ap_state_h, sizeof(struct ApState) == 0x40);
COMPILE_TIME_ASSERT(ap_state_h, offsetof(struct ApState, recv) == 0x0C);
COMPILE_TIME_ASSERT(ap_state_h, offsetof(struct ApState, locations) == 0x18);
COMPILE_TIME_ASSERT(ap_state_h, offsetof(struct ApState, seed) == 0x38);
COMPILE_TIME_ASSERT(ap_state_h, sizeof(struct ApState) <= AP_STATE_SIZE);
COMPILE_TIME_ASSERT(ap_state_h, LEVEL_COUNT <= AP_LOCATION_SLOTS);

#define gApState (*(struct ApState *)AP_STATE_ADDR)

/*
 * The ROM's Archipelago configuration, gApConfig (ap_config.cpp): a const
 * table a patcher or the editor (tools/ApEditor) rewrites in the built ROM.
 * It starts with AP_CONFIG_MAGIC, so it can be found by a scan as well as
 * by the map file's gApConfig.
 *
 *   0x00 magic[8]        "CXSAPCFG"
 *   0x08 version         AP_CONFIG_VERSION
 *   0x09 flags           AP_CONFIG_SOLO: solo mode (see below); clear:
 *                        Archipelago mode. AP_CONFIG_HIDE_ITEMS: the level
 *                        select shows a location's original icon until it is
 *                        checked, instead of the item it holds
 *   0x0A (reserved, 2 bytes)
 *   0x0C bossCrystals[4] the crystals received that show world w's boss
 *   0x10 levelOrder[20]  the level id (0-19) on each numbered slot of the
 *                        level select: slot = world * 5 + entry
 *   0x24 rewards[264]    solo mode: the item (AP_ITEM_*) each location
 *                        gives, by location id (AP_LOCATION_ID)
 *   0x12C display[264]   Archipelago mode: the item each location is shown
 *                        as, by location id; AP_ITEM_OTHER for another
 *                        player's. (Solo mode shows `rewards`.)
 *
 * Archipelago mode: the client writes the received half (gApState.recv).
 * Solo mode: the game writes it itself, from the locations checked and
 * `rewards`, every time the locations change (ApSyncLocations), so the
 * ROM plays alone with its items shuffled.
 *
 * The game copies the table to RAM at boot (gApTable, same layout) and
 * plays by the copy, so it can change without patching the ROM: the seed
 * screen fills it from a seed (solo mode, ap_seed.cpp), and a client may
 * write it (Archipelago mode). Only the mode itself, AP_CONFIG_SOLO, is
 * always read from the ROM (ApIsSolo).
 */
#define AP_CONFIG_VERSION 2
#define AP_CONFIG_SOLO (1 << 0)
#define AP_CONFIG_HIDE_ITEMS (1 << 1)

/* A location's id, the index of `rewards`: level * 8 + its AP_LOC_* bit,
 * or AP_LOCATION_COLOR_GEM + a coloured gem's PROGRESS_BIT_*. */
#define AP_LOCATION_ID(level, bit) ((level) * 8 + (bit))
#define AP_LOCATION_COLOR_GEM (AP_LOCATION_SLOTS * 8)
#define AP_REWARD_SLOTS (AP_LOCATION_COLOR_GEM + 8)

/* The items. The coloured gems and the powers are AP_ITEM_FLAG_BASE plus
 * their PROGRESS_BIT_* (recv.items' bit). */
#define AP_ITEM_NONE 0
#define AP_ITEM_CRYSTAL 1
#define AP_ITEM_CLEAR_GEM 2
#define AP_ITEM_SAPPHIRE_RELIC 3
#define AP_ITEM_GOLD_RELIC 4
#define AP_ITEM_PLATINUM_RELIC 5
#define AP_ITEM_FLAG_BASE 6
#define AP_ITEM_RED_GEM (AP_ITEM_FLAG_BASE + PROGRESS_BIT_RED_GEM)
#define AP_ITEM_YELLOW_GEM (AP_ITEM_FLAG_BASE + PROGRESS_BIT_YELLOW_GEM)
#define AP_ITEM_GREEN_GEM (AP_ITEM_FLAG_BASE + PROGRESS_BIT_GREEN_GEM)
#define AP_ITEM_BLUE_GEM (AP_ITEM_FLAG_BASE + PROGRESS_BIT_BLUE_GEM)
#define AP_ITEM_TURBO_RUN (AP_ITEM_FLAG_BASE + PROGRESS_BIT_TURBO_RUN)
#define AP_ITEM_SUPER_BODY_SLAM (AP_ITEM_FLAG_BASE + PROGRESS_BIT_SUPER_BODY_SLAM)
#define AP_ITEM_TORNADO_SPIN (AP_ITEM_FLAG_BASE + PROGRESS_BIT_TORNADO_SPIN)
#define AP_ITEM_DOUBLE_JUMP (AP_ITEM_FLAG_BASE + PROGRESS_BIT_DOUBLE_JUMP)
#define AP_ITEM_COUNT 14
/* Only in `display`: an item for another player's world (the Archipelago
 * icon). A larger value is shown as this too. */
#define AP_ITEM_OTHER 14
#define AP_ITEM_DISPLAY_COUNT 15

struct ApConfig {
    char magic[8];                          // 0x00
    u8 version;                             // 0x08
    u8 flags;                               // 0x09
    u8 reserved_0a[2];                      // 0x0A
    u8 bossCrystals[WORLD_COUNT];           // 0x0C
    u8 levelOrder[LEVEL_NUMBERED_COUNT];    // 0x10
    u8 rewards[AP_REWARD_SLOTS];            // 0x24
    u8 display[AP_REWARD_SLOTS];            // 0x12C
};

COMPILE_TIME_ASSERT(ap_state_h, WORLD_COUNT == 4 && LEVEL_NUMBERED_COUNT == 20);
COMPILE_TIME_ASSERT(ap_state_h, offsetof(struct ApConfig, levelOrder) == 0x10);
COMPILE_TIME_ASSERT(ap_state_h, offsetof(struct ApConfig, rewards) == 0x24);
COMPILE_TIME_ASSERT(ap_state_h, offsetof(struct ApConfig, display) == 0x12C);
COMPILE_TIME_ASSERT(ap_state_h, sizeof(struct ApConfig) == 0x234);

COMPILE_TIME_ASSERT(ap_state_h, sizeof(struct ApConfig) <= AP_RESERVED_SIZE - AP_STATE_SIZE);

extern const struct ApConfig gApConfig;

/* The tables in use, in RAM. */
#define gApTable (*(struct ApConfig *)AP_TABLE_ADDR)

/* engine/src/game/archipelago/ap_state.cpp */
void ApInit(void);
void ApSetInGame(void);
/* Recomputes `locations` and `localFlags` from a progress block (the
 * committed one, LevelState::saveData). Takes the block's flags byte and
 * level words so this header needs no C++. */
void ApSyncLocations(u8 progressFlags, const u32 *levelWords);
void ApMarkLevelCleared(s32 level);
u8 ApBossShown(s32 world);
/* The level order (gApTable.levelOrder): the level on a level-select
 * slot (the slot itself past the numbered ones), and the slot of a level. */
s32 ApSlotLevel(s32 slot);
s32 ApLevelSlot(s32 level);
/* Solo mode, from the ROM's flag: nothing in RAM can change it. */
s32 ApIsSolo(void);
/* A new game: no location checked. Solo mode also takes the ROM's tables
 * back and forgets the items and the seed. */
void ApNewGame(void);
/* Solo mode: makes the tables from a seed (ap_seed.cpp's generator, by the
 * rules of games/xs/data/ap_logic.json). `info`: AP_SEED_SHUFFLE_LEVELS. */
void ApStartSeed(u32 seed, u8 info);
/* Fills `table`'s boss thresholds, level order and rewards. Returns the
 * tries it took, or 0 when it found none (`table` is then as it was). */
s32 ApGenerate(struct ApConfig *table, u32 seed, s32 shuffleLevels);
/* AP_LOGIC_ID, a checksum of the logic: a seed means the same game only
 * with the same logic. */
u16 ApLogicId(void);
/* The received half, saved in the spare bytes of the save record
 * (SaveData::unused_1c0): 8 bytes per slot, then 5 per slot for the seed
 * (u32, little endian) and its AP_SEED_* byte. A seeded slot has the
 * logic's id as its receivedIndex. ApCanLoadSlot: whether this ROM can
 * play the slot (the same logic, and solo mode, if it is seeded). */
#define AP_SAVE_SEEDS (4 * 8)
#define AP_SAVE_SEED_SIZE 5
s32 ApCanLoadSlot(const u8 *saveSpare, s32 row);
void ApStoreSlot(u8 *saveSpare, s32 row);
void ApLoadSlot(const u8 *saveSpare, s32 row);
void ApResetReceived(void);

/* The received counts and items, for the counters and the gates. */
static inline u8 ApItems(void)
{
    return gApState.recv.items;
}

#endif /* GUARD_AP_STATE_H */

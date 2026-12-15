/* Archipelago support: the RAM block shared with the Archipelago client
 * (engine/include/game/archipelago/ap_state.h, docs/archipelago.md). Not
 * part of the original ROM: linked at the end of the ROM section
 * (games/xs/ldscript.txt). */

extern "C" {
#include "core.h"
#include "game/level/level.h"
#include "game/archipelago/ap_state.h"
#include "constants/level_flags.h"
}

/* gApConfig is in ap_config.cpp, its own file: seen from here it is
 * only extern, so every read of it is a load from the ROM, which the
 * editor and the patcher can rewrite. */

static const char sApMagic[8] = { 'C', 'X', 'S', 'A', 'P', '0', '1', 0 };

/* Sets the block up: zeroes it, then writes the version and the magic,
 * the magic last, so a client that sees it sees the rest set up too.
 * Called once, when the level state is made (LevelState::LevelState). */
void ApInit(void)
{
    u8 *p = (u8 *)&gApState;
    u32 i;

    for (i = 0; i < sizeof(struct ApState); i++)
        p[i] = 0;
    gApState.version = AP_STATE_VERSION;
    gApState.status = AP_STATUS_READY;
    if (gApConfig.flags & AP_CONFIG_SOLO)
        gApState.status |= AP_STATUS_SOLO;
    for (i = 0; i < sizeof(sApMagic); i++)
        gApState.magic[i] = sApMagic[i];
}

void ApSetInGame(void)
{
    gApState.status |= AP_STATUS_IN_GAME;
}

/* The relic locations of a numbered level's best time: each tier whose
 * time it is within (a platinum time is within the gold and sapphire
 * times too, so it checks all three). */
static u8 ApRelicBits(s32 level, u32 time)
{
    u8 bits = 0;

    if (time == 0)
        return 0;
    if (time <= gLevelTable[level].times[0])
        bits |= AP_LOC_SAPPHIRE;
    if (time <= gLevelTable[level].times[1])
        bits |= AP_LOC_GOLD;
    if (time <= gLevelTable[level].times[2])
        bits |= AP_LOC_PLATINUM;
    return bits;
}

static void ApAddCount(u8 *count)
{
    if (*count < 0xFF)
        (*count)++;
}

/* Solo mode: the received half is what the checked locations give
 * (gApConfig.rewards), computed again from all of them, so it can't give
 * an item twice and follows a loaded save. `receivedIndex` is kept. */
static void ApGiveSoloRewards(void)
{
    struct ApReceived r;
    s32 level, bit;

    if (!(gApConfig.flags & AP_CONFIG_SOLO))
        return;
    r.receivedIndex = gApState.recv.receivedIndex;
    r.crystals = r.clearGems = r.sapphireRelics = r.goldRelics = r.platinumRelics = r.items = 0;
    for (level = 0; level < AP_LOCATION_SLOTS + 1; level++) {
        u8 checked;

        if (level < AP_LOCATION_SLOTS)
            checked = gApState.locations[level];
        else
            checked = gApState.localFlags & 0x0F; // the coloured gems
        for (bit = 0; bit < 8; bit++) {
            u8 item;

            if (!(checked & (1 << bit)))
                continue;
            item = gApConfig.rewards[AP_LOCATION_ID(level, bit)];
            if (item == AP_ITEM_CRYSTAL)
                ApAddCount(&r.crystals);
            else if (item == AP_ITEM_CLEAR_GEM)
                ApAddCount(&r.clearGems);
            else if (item == AP_ITEM_SAPPHIRE_RELIC)
                ApAddCount(&r.sapphireRelics);
            else if (item == AP_ITEM_GOLD_RELIC)
                ApAddCount(&r.goldRelics);
            else if (item == AP_ITEM_PLATINUM_RELIC)
                ApAddCount(&r.platinumRelics);
            else if (item >= AP_ITEM_FLAG_BASE && item < AP_ITEM_FLAG_BASE + 8)
                r.items |= 1 << (item - AP_ITEM_FLAG_BASE);
        }
    }
    gApState.recv = r;
}

/* The locations of a progress block. `AP_LOC_CLEARED` is kept: it is set
 * when a level is won (ApMarkLevelCleared), and for a boss also follows
 * its power bit, so it is right after a load too. */
void ApSyncLocations(u8 progressFlags, const u32 *levelWords)
{
    s32 i;

    for (i = 0; i < LEVEL_COUNT; i++) {
        u32 w = levelWords[i];
        u8 loc = gApState.locations[i] & AP_LOC_CLEARED;

        loc |= w & (LEVEL_FLAG_CRYSTAL | LEVEL_FLAG_CRATE_GEM | LEVEL_FLAG_GEM_PATH_GEM);
        if (i < LEVEL_NUMBERED_COUNT) {
            loc |= ApRelicBits(i, (w & LEVEL_FLAG_TIME_MASK) >> LEVEL_FLAG_TIME_SHIFT);
            if (w & LEVEL_FLAG_CRYSTAL)
                loc |= AP_LOC_CLEARED;
        }
        gApState.locations[i] = loc;
    }
    gApState.localFlags = progressFlags;
    ApGiveSoloRewards();
}

void ApMarkLevelCleared(s32 level)
{
    if (level >= 0 && level < LEVEL_COUNT) {
        gApState.locations[level] |= AP_LOC_CLEARED;
        ApGiveSoloRewards();
    }
}

/* Whether world `world`'s boss entry shows on the level select. */
u8 ApBossShown(s32 world)
{
    if (world < 0 || world >= WORLD_COUNT)
        return 0;
    return gApState.recv.crystals >= gApConfig.bossCrystals[world];
}

/* The level on numbered slot `slot` (world * LEVELS_PER_WORLD + entry);
 * a level id out of range (a bad table) leaves the slot's own level. */
s32 ApSlotLevel(s32 slot)
{
    if (slot >= 0 && slot < LEVEL_NUMBERED_COUNT) {
        s32 level = gApConfig.levelOrder[slot];

        if (level < LEVEL_NUMBERED_COUNT)
            return level;
    }
    return slot;
}

s32 ApLevelSlot(s32 level)
{
    s32 slot;

    for (slot = 0; slot < LEVEL_NUMBERED_COUNT; slot++) {
        if (ApSlotLevel(slot) == level)
            return slot;
    }
    return level;
}

/* The received half in the save record's spare bytes, 8 a slot. */
void ApStoreSlot(u8 *saveSpare, s32 row)
{
    const u8 *src = (const u8 *)&gApState.recv;
    u8 *dst = saveSpare + row * sizeof(struct ApReceived);
    u32 i;

    for (i = 0; i < sizeof(struct ApReceived); i++)
        dst[i] = src[i];
}

void ApLoadSlot(const u8 *saveSpare, s32 row)
{
    const u8 *src = saveSpare + row * sizeof(struct ApReceived);
    u8 *dst = (u8 *)&gApState.recv;
    u32 i;

    for (i = 0; i < sizeof(struct ApReceived); i++)
        dst[i] = src[i];
    ApSetInGame();
}

void ApResetReceived(void)
{
    u8 *dst = (u8 *)&gApState.recv;
    u32 i;

    for (i = 0; i < sizeof(struct ApReceived); i++)
        dst[i] = 0;
}

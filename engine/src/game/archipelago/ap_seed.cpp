/* Archipelago support: the in-game seeds of solo mode (docs/archipelago.md,
 * "In-game seeds"): makes a level order and a table of rewards from a
 * 32-bit seed. Not part of the original ROM: linked at the end of the ROM
 * section (games/xs/ldscript.txt).
 *
 * The rules, what each location needs, come from games/xs/data/ap_logic.json
 * (constants/ap_logic.h, written by tools/ap_logic.py). tools/ap_seed.py is
 * this file in Python and must give the same tables: change both together,
 * and raise GENERATOR_VERSION in tools/ap_logic.py.
 *
 * The items go in by "assumed fill": each progression item in turn is put in
 * a random place that can be reached with all the ones not placed yet. When
 * one has no such place, everything is dealt again. */

extern "C" {
#include "core.h"
#include "game/archipelago/ap_state.h"
}

/* agbcp aligns every struct to 4 bytes: 12 bytes each. */
struct ApLogicLocation {
    u16 id;     // AP_LOCATION_ID
    u8 level;   // LEVEL_*
    u8 altCount;
    u8 alts[7]; // reached with all the items (recv.items' bits) of any one
};

#include "constants/ap_logic.h"

/* Tries before it gives up, and before it stops shuffling the levels. No
 * seed of the ROM's logic comes near either (docs/archipelago.md). */
#define MAX_TRIES 240
#define MAX_SHUFFLED_TRIES 200

#define NOTHING_PLACED 0xFF

/* The generator's work, on the heap: too big for the stack. */
struct ApFill {
    u32 rng;
    u8 page[LEVEL_COUNT]; // the world of each level's slot
    u8 order[LEVEL_NUMBERED_COUNT];
    u8 progression[AP_LOGIC_PROGRESSION];
    u8 filler[AP_LOGIC_FILLER];
    u8 placed[AP_LOGIC_LOCATIONS];  // the item, or NOTHING_PLACED
    u8 reached[AP_LOGIC_LOCATIONS]; // by the last Reach
    u8 pending[AP_LOGIC_LOCATIONS];

    s32 Random(s32 max);
    void Shuffle(u8 *items, s32 count);
    s32 Reach(s32 firstHeld, s32 locationCount);
    s32 Try(s32 shuffleLevels);
};

/* 0 to max - 1 (max at most 65536): xorshift32, its high half scaled. */
s32 ApFill::Random(s32 max)
{
    u32 x = rng;

    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    rng = x;
    return ((x >> 16) * max) >> 16;
}

void ApFill::Shuffle(u8 *items, s32 count)
{
    s32 i;

    for (i = count - 1; i > 0; i--) {
        s32 j = Random(i + 1);
        u8 t = items[i];

        items[i] = items[j];
        items[j] = t;
    }
}

/* Finds the locations (of the first `locationCount`) that can be reached
 * holding the progression items from `firstHeld` on, and those met on the
 * way. Returns how many. */
s32 ApFill::Reach(s32 firstHeld, s32 locationCount)
{
    s32 crystals = 0;
    s32 items = 0;
    s32 openWorld = 0; // the last world open: the bosses beaten
    s32 left = locationCount;
    s32 i;
    u8 found;

    for (i = firstHeld; i < AP_LOGIC_PROGRESSION; i++) {
        if (progression[i] == AP_ITEM_CRYSTAL)
            crystals++;
        else if (progression[i] >= AP_ITEM_FLAG_BASE)
            items |= 1 << (progression[i] - AP_ITEM_FLAG_BASE);
    }
    for (i = 0; i < locationCount; i++) {
        pending[i] = i;
        reached[i] = 0;
    }
    do {
        s32 kept = 0;

        found = 0;
        for (i = 0; i < left; i++) {
            s32 at = pending[i];
            const struct ApLogicLocation *loc = &sLogicLocations[at];
            s32 world = page[loc->level];
            s32 n;

            if (world > openWorld)
                goto keep;
            if (loc->level >= LEVEL_FIRST_BOSS && crystals < sLogicBossCrystals[world])
                goto keep;
            for (n = 0; n < loc->altCount; n++) {
                if ((loc->alts[n] & items) == loc->alts[n])
                    break;
            }
            if (n == loc->altCount)
                goto keep;
            reached[at] = 1;
            found = 1;
            if (placed[at] == AP_ITEM_CRYSTAL)
                crystals++;
            else if (placed[at] >= AP_ITEM_FLAG_BASE && placed[at] != NOTHING_PLACED)
                items |= 1 << (placed[at] - AP_ITEM_FLAG_BASE);
            if (loc->level >= LEVEL_FIRST_BOSS && openWorld <= world)
                openWorld = world + 1;
            continue;
        keep:
            pending[kept++] = at;
        }
        left = kept;
    } while (found && left != 0);
    return locationCount - left;
}

/* Deals everything once; whether all of it can be reached. */
s32 ApFill::Try(s32 shuffleLevels)
{
    s32 i, k;

    for (i = 0; i < LEVEL_NUMBERED_COUNT; i++)
        order[i] = i;
    if (shuffleLevels)
        Shuffle(order, LEVEL_NUMBERED_COUNT);
    for (i = 0; i < LEVEL_NUMBERED_COUNT; i++)
        page[order[i]] = i / LEVELS_PER_WORLD;
    for (i = 0; i < WORLD_COUNT; i++)
        page[LEVEL_FIRST_BOSS + i] = i;
    for (i = 0; i < AP_LOGIC_PROGRESSION; i++)
        progression[i] = sLogicProgression[i];
    for (i = 0; i < AP_LOGIC_LOCATIONS; i++)
        placed[i] = NOTHING_PLACED;
    Shuffle(progression, AP_LOGIC_PROGRESSION);

    for (k = 0; k < AP_LOGIC_PROGRESSION; k++) {
        s32 free = 0;

        Reach(k + 1, AP_LOGIC_CAPABLE);
        for (i = 0; i < AP_LOGIC_CAPABLE; i++) {
            if (reached[i] && placed[i] == NOTHING_PLACED)
                free++;
        }
        if (free == 0)
            return 0;
        free = Random(free);
        for (i = 0; i < AP_LOGIC_CAPABLE; i++) {
            if (reached[i] && placed[i] == NOTHING_PLACED && free-- == 0)
                break;
        }
        placed[i] = progression[k];
    }
    if (Reach(AP_LOGIC_PROGRESSION, AP_LOGIC_LOCATIONS) != AP_LOGIC_LOCATIONS)
        return 0;

    for (i = 0; i < AP_LOGIC_FILLER; i++)
        filler[i] = sLogicFiller[i];
    Shuffle(filler, AP_LOGIC_FILLER);
    k = 0;
    for (i = 0; i < AP_LOGIC_LOCATIONS; i++) {
        if (placed[i] == NOTHING_PLACED)
            placed[i] = filler[k++];
    }
    return 1;
}

s32 ApGenerate(struct ApConfig *table, u32 seed, s32 shuffleLevels)
{
    ApFill *fill = new ApFill;
    s32 tries, i;

    /* the seed's bits spread out, another start for each option; xorshift
     * can't start from 0 */
    fill->rng = (seed * 0x9E3779B1) ^ (shuffleLevels ? 0x9E3779B9 : 0x7F4A7C15);
    if (fill->rng == 0)
        fill->rng = 1;
    for (tries = 1; tries <= MAX_TRIES; tries++) {
        if (fill->Try(shuffleLevels && tries <= MAX_SHUFFLED_TRIES))
            break;
    }
    if (tries > MAX_TRIES) {
        delete fill;
        return 0;
    }
    for (i = 0; i < WORLD_COUNT; i++)
        table->bossCrystals[i] = sLogicBossCrystals[i];
    for (i = 0; i < LEVEL_NUMBERED_COUNT; i++)
        table->levelOrder[i] = fill->order[i];
    for (i = 0; i < AP_REWARD_SLOTS; i++)
        table->rewards[i] = AP_ITEM_NONE;
    for (i = 0; i < AP_LOGIC_LOCATIONS; i++)
        table->rewards[sLogicLocations[i].id] = fill->placed[i];
    delete fill;
    return tries;
}

u16 ApLogicId(void)
{
    return AP_LOGIC_ID;
}

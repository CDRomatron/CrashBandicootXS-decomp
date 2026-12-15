/* The save block's statistics, GameProgress's methods (#766,
 * engine/include/game/level/game_progress.hpp): GetLives (GetProgressLives), the relic, gem
 * and crystal counts, and GetCompletionPercent. Split from the end of
 * menus/power_dialog_draw.cpp and the start of gfx/graphics.cpp (#767);
 * both were old_agbcc, as this file is. */

#include "game/level/game_progress.hpp"
#include "game/ui/menus.hpp"

extern "C" {
#include "core.h"
#include <libgcc.h>
#include "game/level/level.h"
#include "globals.h"
}

using Game::Level::GameProgress;

/* gLevelTable's time-trial thresholds (`level_info.times`, level.h):
 * CountSapphireRelics/CountGoldRelics/CountPlatinumRelics each count how
 * many of the numbered levels' records (LEVEL_NUMBERED_COUNT, 20 with
 * the ROM's levels) fall between two adjacent thresholds (times[0]/[1]
 * for one function, times[1]/[2] for the next, and just times[2] alone
 * for the simplest one). */

s32 GameProgress::GetLives() const
{
    return lives;
}

/* The save block's counts (the pause menu's pages, the save menu's rows,
 * the game-over screen's totals). The relics are the time-trial medals:
 * a platinum relic for a time within the level's times[2], gold within
 * times[1], sapphire within times[0]. */
/* Archipelago: every count is of the items *received* (gApState.recv,
 * game/archipelago/ap_state.h), not of this block, which records what was
 * picked up in this game (the locations). So the counts are the same for
 * every block they are called on. Each level has three relic locations,
 * so up to 3 * RELIC_TOTAL relics can be received. */
s32 GameProgress::CountPlatinumRelics() const
{
    return gApState.recv.platinumRelics;
}

s32 GameProgress::CountGoldRelics() const
{
    return gApState.recv.goldRelics;
}

s32 GameProgress::CountSapphireRelics() const
{
    return gApState.recv.sapphireRelics;
}

s32 GameProgress::CountRelics() const
{
    return CountSapphireRelics() + CountGoldRelics() + CountPlatinumRelics();
}

/* The clear gems and the four coloured gems received. */
s32 GameProgress::CountGems() const
{
    u8 bits = gApState.recv.items;
    s32 result = CountClearGems();

    result += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_RED_GEM);
    result += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_GREEN_GEM);
    result += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_BLUE_GEM);
    result += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_YELLOW_GEM);
    return result;
}

s32 GameProgress::CountClearGems() const
{
    return gApState.recv.clearGems;
}

s32 GameProgress::CountCrystals() const
{
    return gApState.recv.crystals;
}

/* The completion percentage of the items received: the crystals, gems,
 * powers and a third of the relics (three relics a level), out of
 * COMPLETION_TOTAL (72 with the ROM's levels: constants/levels.h), so
 * every item gives 100%. Neo Cortex's Mega-Mix test reads it. */
s32 GameProgress::GetCompletionPercent() const
{
    s32 total = CountCrystals() + CountGems() + CountRelics() / 3;
    u8 bits = gApState.recv.items;
    s32 percent;

    total += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_DOUBLE_JUMP);
    total += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_SUPER_BODY_SLAM);
    total += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_TORNADO_SPIN);
    total += TEST_BIT_SIGN_U(bits, PROGRESS_BIT_TURBO_RUN);
    percent = __divsi3(total * 100, COMPLETION_TOTAL);
    if (percent > 100)
        percent = 100;
    return percent;
}

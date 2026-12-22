/* Archipelago support: the ROM's configuration table, gApConfig
 * (engine/include/game/archipelago/ap_state.h, docs/archipelago.md). Its
 * own file, so that the code reading it (ap_state.cpp) can't fold its
 * values in: a patched ROM must be read as patched. */

extern "C" {
#include "core.h"
#include "game/archipelago/ap_state.h"
}

#if LEVEL_COUNT != 25 || LEVEL_FIRST_BOSS != 20
#error "gApConfig's defaults are the ROM's 25 levels"
#endif

/* A numbered level's default rewards, by AP_LOC_* bit: what the original
 * game gives for each location. */
#define AP_LEVEL_REWARDS                                                              \
    AP_ITEM_CRYSTAL, AP_ITEM_CLEAR_GEM, AP_ITEM_CLEAR_GEM, AP_ITEM_SAPPHIRE_RELIC,     \
        AP_ITEM_GOLD_RELIC, AP_ITEM_PLATINUM_RELIC, AP_ITEM_NONE, AP_ITEM_NONE
/* A boss's: its power, for beating it (AP_LOC_CLEARED, bit 6). */
#define AP_BOSS_REWARDS(power) 0, 0, 0, 0, 0, 0, power, 0
#define AP_NO_REWARDS 0, 0, 0, 0, 0, 0, 0, 0

/* Every location's item in the original game, by location id. */
#define AP_DEFAULT_ITEMS \
        /* levels 0-19, the numbered levels */                                                     \
        AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS,  \
        AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS,  \
        AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS,  \
        AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS, AP_LEVEL_REWARDS,  \
        /* 20-23, the bosses */                                                                    \
        AP_BOSS_REWARDS(AP_ITEM_SUPER_BODY_SLAM), /* Dingodile */                                  \
        AP_BOSS_REWARDS(AP_ITEM_DOUBLE_JUMP), /* N. Gin */                                         \
        AP_BOSS_REWARDS(AP_ITEM_TORNADO_SPIN), /* Tiny */                                          \
        AP_BOSS_REWARDS(AP_ITEM_TURBO_RUN), /* Neo Cortex */                                       \
        /* 24, mega-mix (the goal), and 25-31, no levels */                                        \
        AP_NO_REWARDS, AP_NO_REWARDS, AP_NO_REWARDS, AP_NO_REWARDS, AP_NO_REWARDS, AP_NO_REWARDS,  \
        AP_NO_REWARDS, AP_NO_REWARDS,                                                              \
        /* the coloured gems, by PROGRESS_BIT_*: red, yellow, green, blue */                       \
        AP_ITEM_RED_GEM, AP_ITEM_YELLOW_GEM, AP_ITEM_GREEN_GEM, AP_ITEM_BLUE_GEM, 0, 0, 0, 0

/* The ROM's configuration (ap_state.h): Archipelago mode, the original
 * level order and boss thresholds, and the original game's items in
 * both tables. The editor (tools/ApEditor) and the patcher rewrite it in the
 * built ROM. */
const struct ApConfig gApConfig = {
    { 'C', 'X', 'S', 'A', 'P', 'C', 'F', 'G' },
    AP_CONFIG_VERSION,
    0, // flags: Archipelago mode
    { 0, 0 },
    { 5, 10, 15, 20 },
    { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19 },
    { AP_DEFAULT_ITEMS }, // rewards
    { AP_DEFAULT_ITEMS }, // display
};

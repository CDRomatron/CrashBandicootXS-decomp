#include "game/ui/menus.hpp"
#include "game/level/level_state.hpp"
#include "game/ui/seed_screen.hpp"
#include "engine/text/font.hpp"

extern "C" {
#include "engine/util/util.h"
#include "engine/sys/memory.h"
#include "game/level/level.h"
#include "globals.h"
#include "engine/util/math_util.h"
}

using Game::Entities::Sprite;
using Game::Entities::UiSprite;
using Game::Level::GameProgress;
using Game::Ui::PauseMenu;
using Game::Ui::SeedPictures;

/* The pause menu's five info pages (PauseMenu, menus.hpp), built by
 * InitInfo (pause_menu_info.cpp): each page's icons, and its numbers as
 * text for the drawing code. Built with old_agbcc, now old_agbcp
 * (Makefile OLD_AGBCC_OBJS). */

/* Puts an icon at a fixed position. The ROM calls Entity::SetPixelPos
 * out of line here (an inline method, which g++ would inline), so this
 * calls its C name, SetEntityPixelPos, as level_select.cpp does. */
static inline void SetIconPos(Sprite *s, const struct vec2 *p)
{
    SetEntityPixelPos(s, p->x, p->y);
}

/* The crystals page: the crystal icon, the crystals found and the
 * CRYSTAL_TOTAL to find. */
void PauseMenu::InitCrystalsPage()
{
    crystalIcon = new UiSprite;
    SetIconBank(crystalIcon, 37);
    SetIconPos(crystalIcon, &gPauseCrystalIconPos);
    crystalIcon->palette = crystalIcon->GetAnimPaletteSlot();
    FormatDecimal(progress->CountCrystals(), crystalCount);
    FormatDecimal(CRYSTAL_TOTAL, crystalTotal);
}

/* The powers page: the four powers' icons. `icons[i] = icon = new
 * UiSprite` computes the slot's address before the allocation, which also
 * keeps the loop from being strength-reduced, as in the ROM. */
void PauseMenu::InitPowersPage()
{
    s32 i;

    for (i = 0; i < (s32)ARRAY_COUNT(powerIcons); i++) {
        UiSprite *icon;

        powerIcons[i] = icon = new UiSprite;
        SetIconBank(icon, 38);
        icon->StartAnim(gPausePowerIconFrames[i]);
        SetIconPos(powerIcons[i], &gPausePowerIconPos[i]);
        powerIcons[i]->palette = powerIcons[i]->GetAnimPaletteSlot();
    }
}

/* The gems page: the five gems' icons at half size, the clear gems and
 * colored gems found, and the GEM_TOTAL to find. */
void PauseMenu::InitGemsPage()
{
    s32 i;
    s32 a, b;

    for (i = 0; i < (s32)ARRAY_COUNT(gemIcons); i++) {
        UiSprite *icon;

        gemIcons[i] = icon = new UiSprite;
        SetIconBank(icon, 32);
        icon->StartAnim(gPauseGemIconFrames[i]);
        SetIconPos(gemIcons[i], &gPauseGemIconPos[i]);
        gemIcons[i]->palette = gemIcons[i]->GetAnimPaletteSlot();
        gemIcons[i]->affine = Q8(0.5);
    }

    /* `a` is needed: inlined, the code is 2 instructions shorter */
    a = progress->CountClearGems();
    /* `b` is needed: inlined, the code is 4 instructions shorter */
    b = progress->CountGems();
    FormatDecimal(a, clearGemCount);
    FormatDecimal(b, gemCount);
    FormatDecimal(GEM_TOTAL, gemTotal);
}

/* The relics page: the three relics' icons at half size, the sapphire,
 * gold and platinum relics won, their total and the RELIC_TOTAL to win. */
void PauseMenu::InitRelicsPage()
{
    s32 i;

    for (i = 0; i < (s32)ARRAY_COUNT(relicIcons); i++) {
        UiSprite *icon;

        relicIcons[i] = icon = new UiSprite;
        SetIconBank(icon, 33);
        icon->StartAnim(gPauseRelicIconFrames[i]);
        SetIconPos(relicIcons[i], &gPauseRelicIconPos[i]);
        relicIcons[i]->palette = relicIcons[i]->GetAnimPaletteSlot();
        relicIcons[i]->affine = Q8(0.5);
    }

    FormatDecimal(progress->CountSapphireRelics(), sapphireCount);
    FormatDecimal(progress->CountGoldRelics(), goldCount);
    FormatDecimal(progress->CountPlatinumRelics(), platinumCount);
    FormatDecimal(progress->CountRelics(), relicCount);
    FormatDecimal(3 * RELIC_TOTAL, relicTotal); // Archipelago: three relics a level
}

/* The time trial page (docs/rom_map.md's overlay_ui "Correction"
 * section): the level's best time (the save block's `time:13`, game_progress.hpp)
 * as text, and the medal icon, the best relic the time won against the
 * level's thresholds in gLevelTable. `trialEarned` is set for a time
 * within times[0], the sapphire. */
void PauseMenu::InitTimeTrialPage()
{
    s32 levelIdx;
    u32 time;
    const struct level_info *entry;
    u8 earned;

    levelIdx = gLevelState->GetCurrentLevel();

    /* A byte offset, not an index: keeps the ROM's `idx*4 + 4`
     * computed before the base is loaded. */
    s32 off = levelIdx * 4 + offsetof(GameProgress, levels);

    time = (u16)*(u32 *)((u8 *)progress + off) >> 3;
    FormatCentiseconds(time, timeText);
    entry = &gLevelTable[levelIdx];
    earned = 0;
    if (time != 0 && time <= entry->times[0])
        earned = 1;
    trialEarned = earned;

    trialIcon = new UiSprite;
    SetIconBank(trialIcon, 33);
    SetIconPos(trialIcon, &gPauseTimeTrialIconPos);

    if (time != 0) {
        if (time <= entry->times[0])
            trialIcon->StartAnim(gPauseRelicIconFrames[2]);
        if (time <= entry->times[1])
            trialIcon->StartAnim(gPauseRelicIconFrames[1]);
        if (time <= entry->times[2])
            trialIcon->StartAnim(gPauseRelicIconFrames[0]);
        trialIcon->palette = trialIcon->GetAnimPaletteSlot();
    }
}

/* Archipelago: the seed page, only when the game is of a seed: its
 * pictures in two rows, whether the levels are shuffled too. */
void PauseMenu::InitSeedPage()
{
    seedPictures = 0;
    if (ApIsSolo() && (gApState.seedInfo & AP_SEED_ACTIVE)) {
        seedPictures = new SeedPictures;
        seedPictures->Set(gApState.seed);
    }
}

void PauseMenu::DrawSeedPage()
{
    const u8 *label;
    s32 i;

    for (i = 0; i < SeedPictures::COUNT; i++)
        seedPictures->DrawAt(i, DISPLAY_ART_X + 164 + (i & 3) * 20, DISPLAY_ART_Y + 80 + (i >> 2) * 24, 1);
    label = (const u8 *)"levels:";
    gSmallFont->SetPos(DISPLAY_ART_X + 0xc2 - ((u32)gSmallFont->MeasureText(label) >> 1), DISPLAY_ART_Y + 0x78);
    gSmallFont->DrawText(label);
    label = (const u8 *)((gApState.seedInfo & AP_SEED_SHUFFLE_LEVELS) ? "shuffled" : "original");
    gSmallFont->SetPos(DISPLAY_ART_X + 0xc2 - ((u32)gSmallFont->MeasureText(label) >> 1), DISPLAY_ART_Y + 0x83);
    gSmallFont->DrawText(label);
}

/* Archipelago: gives the palettes to the page shown. The seed's pictures and
 * the other pages' icons don't fit in the 16 together. */
void PauseMenu::AssignPalettes()
{
    s32 i;

    if (seedPictures == 0)
        return;
    gPaletteCache->FreeUnlockedSlots();
    gSmallFont->ResetPalette();
    gLargeFont->ResetPalette();
    blinkEyes->palette = blinkEyes->GetAnimPaletteSlot();
    if (page == 5) {
        seedPictures->AssignPalettes();
        return;
    }
    crystalIcon->palette = crystalIcon->GetAnimPaletteSlot();
    trialIcon->palette = trialIcon->GetAnimPaletteSlot();
    for (i = 0; i < (s32)ARRAY_COUNT(powerIcons); i++)
        powerIcons[i]->palette = powerIcons[i]->GetAnimPaletteSlot();
    for (i = 0; i < (s32)ARRAY_COUNT(gemIcons); i++)
        gemIcons[i]->palette = gemIcons[i]->GetAnimPaletteSlot();
    for (i = 0; i < (s32)ARRAY_COUNT(relicIcons); i++)
        relicIcons[i]->palette = relicIcons[i]->GetAnimPaletteSlot();
}

/* Archipelago support: showing the item a location holds
 * (engine/include/game/archipelago/ap_display.hpp, docs/archipelago.md).
 * Not part of the original ROM: linked at the end of the ROM section
 * (games/xs/ldscript.txt).
 *
 * A pickup's `kind` (EVENT_*) stays the original one, and it is what
 * decides which location the pickup checks; only the art changes. */

#include "game/archipelago/ap_display.hpp"
#include "game/level/level_state.hpp"
#include "game/level/spawners.hpp"
#include "engine/audio/audio.hpp"

extern "C" {
#include "core.h"
#include "globals.h"
#include "constants/events.h"
#include "constants/sfx.h"
#include "engine/text/text.h"
#include "engine/sys/system.h"
#include "game/level/level.h"
}

using Engine::Gfx::PaletteCache;
using Game::Entities::MovingSprite;
using Game::Entities::PartList;
using Game::Entities::Sprite;
using Game::Level::EntitySpawner;

#define BANK_SPARKLES 0x2B
#define SPARKLE_APPEAR 2 // the crate gem's, when it appears

#define NO_SLOT 0xFF

/* An item's art: sprite bank, animation and collect effect (BANK_SPARKLES'
 * animation). `tinted`: the effect is drawn in the item's own palette,
 * which is a ramp from light to dark as the gems' are. */
struct ApItemArt {
    u8 bank;
    u8 anim;
    u8 sparkle;
    u8 tinted;
};

static const struct ApItemArt sItemArt[AP_ITEM_DISPLAY_COUNT] = {
    /* nothing: a wumpa fruit */ { 35, 0, 1, 0 },
    /* crystal */ { 37, 0, 4, 1 },
    /* clear gem */ { 32, 1, 1, 1 },
    /* sapphire relic */ { 33, 0, 6, 1 },
    /* gold relic */ { 33, 2, 0, 1 },
    /* platinum relic */ { 33, 1, 1, 1 },
    /* red gem */ { 32, 3, 5, 1 },
    /* yellow gem */ { 32, 0, 0, 1 },
    /* green gem */ { 32, 2, 3, 1 },
    /* blue gem */ { 32, 4, 6, 1 },
    /* turbo run */ { 38, 1, 1, 0 },
    /* super body slam */ { 38, 3, 1, 0 },
    /* tornado spin */ { 38, 0, 1, 0 },
    /* double jump */ { 38, 2, 1, 0 },
    /* another player's item */ { 56, 0, 1, 0 },
};

/* The palettes only items use, which ReservePalette may take back. */
static const u8 sItemPalettes[12] = { 49, 50, 51, 52, 53, 54, 55, 56, 60, 117, 125, NO_SLOT };

s32 ApDisplayItem(s32 location)
{
    s32 item;

    if (gApConfig.flags & AP_CONFIG_SOLO)
        item = gApConfig.rewards[location];
    else
        item = gApConfig.display[location];
    if (item > AP_ITEM_OTHER)
        item = AP_ITEM_OTHER;
    return item;
}

/* What the original game has at a numbered level's or a gem's location. */
static s32 OriginalItem(s32 location)
{
    s32 bit = location & 7;

    if (location >= AP_LOCATION_COLOR_GEM)
        return AP_ITEM_FLAG_BASE + bit;
    if (bit == 0)
        return AP_ITEM_CRYSTAL;
    if (bit <= 2)
        return AP_ITEM_CLEAR_GEM;
    return AP_ITEM_SAPPHIRE_RELIC + (bit - 3);
}

s32 ApLevelSelectItem(s32 location, s32 checked)
{
    if ((gApConfig.flags & AP_CONFIG_HIDE_ITEMS) && !checked)
        return OriginalItem(location);
    return ApDisplayItem(location);
}

void ApSetItemArt(Sprite *part, s32 item)
{
    part->bank = gSpriteBankSet->Bank(sItemArt[item].bank);
    part->StartAnim(sItemArt[item].anim);
}

/* The location a pickup of `kind` checks in the current level, or -1. */
static s32 PickupLocation(s32 kind)
{
    switch (kind) {
    case EVENT_CRYSTAL:
        return AP_LOCATION_ID(gLevelState->room.level, 0);
    case EVENT_CRATE_GEM:
        return AP_LOCATION_ID(gLevelState->room.level, 1);
    case EVENT_GEM_PATH_GEM:
        return AP_LOCATION_ID(gLevelState->room.level, 2);
    case EVENT_RED_GEM:
        return AP_LOCATION_COLOR_GEM + PROGRESS_BIT_RED_GEM;
    case EVENT_YELLOW_GEM:
        return AP_LOCATION_COLOR_GEM + PROGRESS_BIT_YELLOW_GEM;
    case EVENT_GREEN_GEM:
        return AP_LOCATION_COLOR_GEM + PROGRESS_BIT_GREEN_GEM;
    case EVENT_BLUE_GEM:
        return AP_LOCATION_COLOR_GEM + PROGRESS_BIT_BLUE_GEM;
    case EVENT_POWER_DOUBLE_JUMP:
    case EVENT_POWER_TORNADO_SPIN:
    case EVENT_POWER_BODY_SLAM:
    case EVENT_POWER_TURBO_RUN:
        return AP_LOCATION_ID(gLevelState->room.level, 6);
    }
    return -1;
}

static s32 ListUsesSlot(PartList *list, s32 slot)
{
    s32 i;

    if (list == 0)
        return 0;
    for (i = 0; i < list->count; i++) {
        if (list->items[i] != 0 && list->items[i]->palette == slot)
            return 1;
    }
    return 0;
}

/* Makes sure palette `id` can get an OBJ palette slot. The cache only
 * gives slots back between rooms, and a full one hands out slot 0, wrong
 * colours: Final Countdown fills all 16 as it loads, before its crate gem
 * appears. If none is free, the slot of an item palette that no sprite in
 * the room uses any more (a collected pickup's) is freed. */
static void ReservePalette(s32 id)
{
    PaletteCache *cache = gPaletteCache;
    s32 i;

    if (cache->slotOf[id] != NO_SLOT)
        return;
    for (i = 0; i < 16; i++) {
        if (cache->isFree[i])
            return;
    }
    for (i = 0; sItemPalettes[i] != NO_SLOT; i++) {
        s32 slot = cache->slotOf[sItemPalettes[i]];

        if (slot == NO_SLOT || cache->locked[slot])
            continue;
        if (ListUsesSlot(gTouchableList, slot) || ListUsesSlot(gCollidableList, slot) ||
            ListUsesSlot(gForegroundList, slot) || ListUsesSlot(gDecorationList, slot) ||
            ListUsesSlot(gUpdateOnlyPartList, slot))
            continue;
        cache->FreeSlot(slot);
        return;
    }
}

static void SetPickupPalette(Sprite *part)
{
    ReservePalette(part->bank->anims[part->tag].paletteId);
    part->palette = part->GetAnimPaletteSlot();
}

void ApDressPickup(Sprite *part)
{
    s32 location = PickupLocation(part->kind);

    if (location < 0)
        return;
    ApSetItemArt(part, ApDisplayItem(location));
    SetPickupPalette(part);
}

struct aabb ApPickupHitbox(Sprite *part)
{
    const struct sprite_bank *bank = part->bank;
    s32 tag = part->tag;
    struct aabb box;

    if (PickupLocation(part->kind) >= 0) {
        s32 original;

        /* no slot was left when it appeared: try again, one may have been
         * freed since (checked every frame, as this is) */
        if (gPaletteCache->slotOf[bank->anims[tag].paletteId] == NO_SLOT)
            SetPickupPalette(part);
        /* every gem has the same box, and so has every power */
        if (part->kind == EVENT_CRYSTAL)
            original = 37;
        else if (part->kind >= EVENT_POWER_DOUBLE_JUMP)
            original = 38;
        else
            original = 32;
        part->bank = gSpriteBankSet->Bank(original);
        part->tag = 0;
    }
    box = part->GetAnimHitbox();
    part->bank = bank;
    part->tag = tag;
    return box;
}

/* `collected`: the effect of picking `part` up; else the crate gem's, when
 * it appears. */
void ApSpawnPickupSparkle(Sprite *part, s32 collected)
{
    s32 location = PickupLocation(part->kind);
    const struct ApItemArt *art;
    MovingSprite *effect;
    PaletteCache *cache = gPaletteCache;
    s32 anim, id, hadSlot;

    /* a power ends the room at once, with no effect */
    if (location < 0 || part->kind >= EVENT_POWER_DOUBLE_JUMP)
        return;
    art = &sItemArt[ApDisplayItem(location)];
    anim = collected ? art->sparkle : SPARKLE_APPEAR;
    id = gSpriteBankSet->Bank(BANK_SPARKLES)->anims[anim].paletteId;
    hadSlot = cache->slotOf[id] != NO_SLOT;
    if (!art->tinted)
        ReservePalette(id);
    effect = EntitySpawner::Get()->SpawnEffectPart(BANK_SPARKLES, anim, Q8_TO_INT(part->x),
                                                   Q8_TO_INT(part->y), 0);
    if (art->tinted) {
        effect->palette = part->palette;
        /* it was given its own palette first: that slot isn't needed */
        if (!hadSlot && cache->slotOf[id] != NO_SLOT)
            cache->FreeSlot(cache->slotOf[id]);
    } else if (cache->slotOf[id] == NO_SLOT) {
        effect->palette = part->palette;
    }
    effect->mirrorBits.gfxMode = OAM_OBJ_MODE_SEMI_TRANSPARENT;
    effect->f.b.visible = 0;
}

void ApPlayPickupSfx(s32 kind)
{
    s32 location = PickupLocation(kind);
    s32 item = location < 0 ? AP_ITEM_CLEAR_GEM : ApDisplayItem(location);

    if (item == AP_ITEM_CRYSTAL)
        gAudioContext->PlaySfx(SFX_CRYSTAL, 0x100);
    else if (item == AP_ITEM_NONE)
        gAudioContext->PlaySfx(SFX_WUMPA, 0x100);
    else
        gAudioContext->PlaySfx(SFX_GEM, 0x100);
}

const u8 *ApItemTitle(s32 item)
{
    switch (item) {
    case AP_ITEM_TURBO_RUN:
        return GetUiText(0x3F);
    case AP_ITEM_TORNADO_SPIN:
        return GetUiText(0x3E);
    case AP_ITEM_DOUBLE_JUMP:
        return GetUiText(0x3D);
    case AP_ITEM_SUPER_BODY_SLAM:
        return GetUiText(0x3C);
    case AP_ITEM_CRYSTAL:
        return (const u8 *)"crystal";
    case AP_ITEM_CLEAR_GEM:
        return (const u8 *)"clear gem";
    case AP_ITEM_SAPPHIRE_RELIC:
        return (const u8 *)"sapphire relic";
    case AP_ITEM_GOLD_RELIC:
        return (const u8 *)"gold relic";
    case AP_ITEM_PLATINUM_RELIC:
        return (const u8 *)"platinum relic";
    case AP_ITEM_RED_GEM:
        return (const u8 *)"red gem";
    case AP_ITEM_YELLOW_GEM:
        return (const u8 *)"yellow gem";
    case AP_ITEM_GREEN_GEM:
        return (const u8 *)"green gem";
    case AP_ITEM_BLUE_GEM:
        return (const u8 *)"blue gem";
    case AP_ITEM_OTHER:
        return (const u8 *)"multiworld item";
    }
    return (const u8 *)"nothing";
}

const u8 *ApItemText(s32 item)
{
    switch (item) {
    case AP_ITEM_TURBO_RUN:
        return GetUiText(0x43);
    case AP_ITEM_TORNADO_SPIN:
        return GetUiText(0x42);
    case AP_ITEM_DOUBLE_JUMP:
        return GetUiText(0x41);
    case AP_ITEM_SUPER_BODY_SLAM:
        return GetUiText(0x40);
    case AP_ITEM_OTHER:
        return (const u8 *)"you found an item for another player.";
    case AP_ITEM_NONE:
        return (const u8 *)"there was no item here.";
    }
    return (const u8 *)"added to your collection.";
}

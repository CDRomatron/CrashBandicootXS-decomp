#ifndef GUARD_AP_DISPLAY_HPP
#define GUARD_AP_DISPLAY_HPP

/* Archipelago support: what each location looks like
 * (engine/src/game/archipelago/ap_display.cpp, docs/archipelago.md). A
 * pickup, a level-select icon and the screen after a boss show the item the
 * location holds, not the one the original game had there. */

#include "game/entities/sprite_obj.hpp"

extern "C" {
#include "game/archipelago/ap_state.h"
}

/* The item (AP_ITEM_*, AP_ITEM_OTHER included) a location is shown as: its
 * reward in solo mode, its `display` entry in Archipelago mode. */
s32 ApDisplayItem(s32 location);
/* The same for the level select, where AP_CONFIG_HIDE_ITEMS keeps the
 * original item until the location is checked. */
s32 ApLevelSelectItem(s32 location, s32 checked);

/* Gives a sprite an item's bank and animation, from its first frame. The
 * caller sets the palette. */
void ApSetItemArt(Game::Entities::Sprite *part, s32 item);

/* A pickup in a level, which `kind` (EVENT_*) ties to its location: its
 * item's art and palette. */
void ApDressPickup(Game::Entities::Sprite *part);
/* The pickup's touch area: the original pickup's, whatever it looks like. */
struct aabb ApPickupHitbox(Game::Entities::Sprite *part);
/* The collect effect (sprite bank 0x2B) and sound that go with its item. */
void ApSpawnPickupSparkle(Game::Entities::Sprite *part, s32 collected);
void ApPlayPickupSfx(s32 kind);

/* An item's name and description, for the screen after a boss. */
const u8 *ApItemTitle(s32 item);
const u8 *ApItemText(s32 item);

#endif /* GUARD_AP_DISPLAY_HPP */

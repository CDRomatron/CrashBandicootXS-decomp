/* Archipelago support: a seed as eight pictures (SeedPictures,
 * engine/include/game/ui/seed_screen.hpp), for the seed screen and the
 * pause menu. Not part of the original ROM: linked at the end of the ROM
 * section (games/xs/ldscript.txt). */

#include "game/ui/seed_screen.hpp"

extern "C" {
#include "core.h"
#include "globals.h"
}

using Game::Entities::UiSprite;
using Game::Ui::SeedPictures;

struct SeedPicture {
    u8 bank;
    u8 anim;
    u8 frame;
    s8 dx; // from the picture's middle to its sprite's origin
    s8 dy;
};

/* By value, 0-15. tools/ap_seed.py names them in this order (PICTURES).
 * Changing one changes what a written-down seed means. */
static const struct SeedPicture sSeedPictures[SeedPictures::KINDS] = {
    /* 0 crystal */ { 37, 0, 0, 0, 0 },
    /* 1 clear gem */ { 32, 1, 0, 0, 0 },
    /* 2 red gem */ { 32, 3, 0, 0, 0 },
    /* 3 yellow gem */ { 32, 0, 0, 0, 0 },
    /* 4 green gem */ { 32, 2, 0, 0, 0 },
    /* 5 blue gem */ { 32, 4, 0, 0, 0 },
    /* 6 sapphire relic */ { 33, 0, 0, 0, 0 },
    /* 7 gold relic */ { 33, 2, 0, 0, 0 },
    /* 8 platinum relic */ { 33, 1, 0, 0, 0 },
    /* 9 wumpa fruit */ { 35, 0, 0, 0, 0 },
    /* 10 Aku Aku */ { 34, 0, 2, 0, 0 },
    /* 11 stopwatch */ { 36, 0, 1, 0, 0 },
    /* 12 TNT crate */ { 31, 13, 0, 0, 0 },
    /* 13 nitro crate */ { 31, 5, 0, 0, 0 },
    /* 14 ? crate */ { 31, 0, 0, 0, 0 },
    /* 15 arrow crate */ { 31, 2, 0, 0, 0 },
};

SeedPictures::SeedPictures()
{
    s32 i;

    for (i = 0; i < COUNT; i++)
        icons[i] = new UiSprite;
}

SeedPictures::~SeedPictures()
{
    s32 i;

    for (i = 0; i < COUNT; i++)
        delete icons[i];
}

static const struct SeedPicture *PictureOf(UiSprite *icon)
{
    return &sSeedPictures[icon->kind];
}

void SeedPictures::Set(u32 seed)
{
    s32 i;

    for (i = 0; i < COUNT; i++) {
        UiSprite *icon = icons[i];
        const struct SeedPicture *picture;

        icon->kind = (seed >> (28 - i * 4)) & 0xF;
        picture = PictureOf(icon);
        icon->bank = gSpriteBankSet->Bank(picture->bank);
        icon->StartAnim(picture->anim);
        icon->frame = picture->frame;
    }
}

void SeedPictures::AssignPalettes()
{
    s32 i;

    for (i = 0; i < COUNT; i++)
        icons[i]->palette = icons[i]->GetAnimPaletteSlot();
}

void SeedPictures::DrawAt(s32 i, s32 x, s32 y, s32 half)
{
    UiSprite *icon = icons[i];
    const struct SeedPicture *picture = PictureOf(icon);

    if (half) {
        icon->affine = Q8(0.5);
        icon->SetPixelPos(x + picture->dx / 2, y + picture->dy / 2);
    } else {
        icon->affine = 0;
        icon->SetPixelPos(x + picture->dx, y + picture->dy);
    }
    icon->DrawWithOffset(0, 0);
}

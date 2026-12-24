/* Archipelago support: the seed screen (SeedScreen,
 * engine/include/game/ui/seed_screen.hpp; docs/archipelago.md, "In-game
 * seeds"). Not part of the original ROM: linked at the end of the ROM
 * section (games/xs/ldscript.txt). Set up as the power dialog is
 * (power_dialog.cpp). */

#include "game/ui/seed_screen.hpp"
#include "engine/text/font.hpp"
#include "engine/audio/audio.hpp"
#include "engine/sys/key_input.hpp"
#include "engine/sys/frame_limiter.hpp"
#include "engine/sys/vram_dma_queue.hpp"

extern "C" {
#include "core.h"
#include "globals.h"
#include "constants/sfx.h"
#include "constants/songs.h"
#include "engine/sys/system.h"
#include "engine/text/text.h"
#include "engine/util/util.h"
#include "game/level/level.h"
}

using Engine::Sys::FrameLimiter;
using Engine::Sys::VramDmaQueue;
using Engine::Text::Font;
using Game::Ui::SeedPictures;
using Game::Ui::SeedScreen;

#define PICTURE_SPACING 28
#define PICTURE_Y 51

/* Another seed each time. The player's timing is what is random: the frames
 * since the console was turned on, mixed into the game's own numbers. */
static u32 RandomSeed()
{
    static const u32 sMix = 0x85EBCA6B;
    u32 x = gVBlankCounter * 0x9E3779B1 ^ gRandSeed;

    gRandSeed = gRandSeed * 0x41C64E6D + 0x3039 + gVBlankCounter;
    x ^= x >> 15;
    x *= sMix;
    x ^= x >> 13;
    x *= 0xC2B2AE35;
    x ^= x >> 16;
    return x;
}

static void FormatHex(u8 *out, u32 value, s32 digits)
{
    s32 i;

    for (i = 0; i < digits; i++) {
        s32 d = (value >> ((digits - 1 - i) * 4)) & 0xF;

        out[i] = d < 10 ? '0' + d : 'a' + d - 10;
    }
    out[digits] = 0;
}

static void DrawCentred(Font *font, const char *text, s32 y)
{
    const u8 *s = (const u8 *)text;

    font->SetPos((u32)(DISPLAY_WIDTH - font->MeasureText(s)) >> 1, DISPLAY_ART_Y + y);
    font->DrawText(s);
}

SeedScreen::SeedScreen() : bg(0, 0x1f, 0, 3)
{
    blend.raw = 0;
    blend.bits.effect = 3;
    blend.bits.bdFirst = 1;
    blend.bits.bg0First = 1;
    blend.bits.objFirst = 1;
    bldy.evy = 16;
    *(vu32 *)REG_ADDR_BLDCNT = blend.raw;
    *(vu16 *)REG_ADDR_BLDY = bldy.evy;
    dispcnt.raw = 0;
    dispcnt.bits.objMap1D = 1;
    dispcnt.bits.mode = DISPCNT_MODE_0;
    dispcnt.bits.bg0 = 1;
    dispcnt.bits.obj = 1;
    bg.Load(&gMenuSkyBg);
    frame = 0;
    cursor = 0;
    shuffleLevels = 1;
    FormatHex(logicText, ApLogicId(), 4);
    SetSeed(RandomSeed());
    REG_BG0CNT = bg.GetControl();
    *(vu32 *)REG_ADDR_BG0HOFS = 0;
    gAudioContext->PlaySong(SCREEN_SONG_SAVE_MENU);
}

void SeedScreen::SetSeed(u32 value)
{
    seed = value;
    FormatHex(seedText, value, 8);
    pictures.Set(value);
    /* only what is shown keeps a palette: all 16 pictures' and the font's
     * don't fit */
    gPaletteCache->FreeUnlockedSlots();
    gSmallFont->ResetPalette();
    gLargeFont->ResetPalette();
    pictures.AssignPalettes();
}

s32 SeedScreen::Run()
{
    SeedScreen *screen;
    s32 result;
    u32 seed;
    u8 info;

    mem_free_bytes(MEM_HEAP_BOTH);
    FrameLimiter::WaitForVBlank();
    BACKDROP_COLOR = 0;
    *(vu16 *)REG_ADDR_DISPCNT = 0;
    gPaletteCache->FreeUnlockedSlots();
    gSmallFont->ResetPalette();
    gLargeFont->ResetPalette();
    gObjVramCursor->baseTile = 0;
    gObjVramCursor->Reset();
    gSmallFont->SetTileBase(0);
    gObjVramCursor->Reserve(gSmallFont->GetTileCount() << 5);
    gLargeFont->SetTileBase(gSmallFont->GetTileCount());
    gObjVramCursor->Reserve(gLargeFont->GetTileCount() << 5);
    gObjVramCursor->Mark();

    screen = new SeedScreen;
    result = screen->Loop();
    seed = screen->seed;
    info = screen->shuffleLevels ? AP_SEED_SHUFFLE_LEVELS : 0;
    delete screen;
    gPaletteCache->FreeUnlockedSlots();
    mem_free_bytes(MEM_HEAP_BOTH);

    /* the screen is dark, so the time this takes doesn't show */
    if (result == RESULT_SEED)
        ApStartSeed(seed, info);
    return result != RESULT_BACK;
}

s32 SeedScreen::Loop()
{
    s32 result = -1;

    while (bldy.evy != 0) {
        bldy.evy--;
        Draw();
        CommitFrame();
    }
    do {
        u32 keys;
        s32 shift;

        Draw();
        CommitFrame();
        gInput->Update();
        keys = gKeys.half.pressed;
        shift = (SeedPictures::COUNT - 1 - cursor) * 4;
        if (keys & (A_BUTTON | START_BUTTON)) {
            result = RESULT_SEED;
        } else if (keys & B_BUTTON) {
            result = RESULT_BACK;
        } else if (keys & R_BUTTON) {
            result = RESULT_NO_SEED;
        } else if (keys & L_BUTTON) {
            shuffleLevels ^= 1;
            gAudioContext->PlaySfx(SFX_MENU_MOVE, 0x100);
        } else if (keys & SELECT_BUTTON) {
            SetSeed(RandomSeed());
            gAudioContext->PlaySfx(SFX_MENU_MOVE, 0x100);
        } else if (keys & (DPAD_LEFT | DPAD_RIGHT)) {
            cursor += (keys & DPAD_RIGHT) ? 1 : -1;
            cursor &= SeedPictures::COUNT - 1;
            gAudioContext->PlaySfx(SFX_MENU_MOVE, 0x100);
        } else if (keys & (DPAD_UP | DPAD_DOWN)) {
            u32 value = seed >> shift;

            value += (keys & DPAD_UP) ? 1 : -1;
            SetSeed((seed & ~(0xFu << shift)) | ((value & 0xF) << shift));
            gAudioContext->PlaySfx(SFX_MENU_MOVE, 0x100);
        }
    } while (result < 0);
    gAudioContext->PlaySfx(result == RESULT_BACK ? SFX_MENU_BACK : SFX_MENU_SELECT, 0x100);
    while (bldy.evy != 0x10) {
        bldy.evy++;
        Draw();
        CommitFrame();
    }
    dispcnt.raw = 0;
    dispcnt.bits.objMap1D = 1;
    CommitFrame();
    return result;
}

void SeedScreen::Draw()
{
    s32 left = DISPLAY_CENTER_X - PICTURE_SPACING * SeedPictures::COUNT / 2 + PICTURE_SPACING / 2;
    s32 x, i;

    gOamBuffer->Reset();
    gObjVramCursor->Rewind();
    for (i = 0; i < SeedPictures::COUNT; i++)
        pictures.DrawAt(i, left + i * PICTURE_SPACING, DISPLAY_ART_Y + PICTURE_Y, 0);

    /* the arrows of the picture chosen */
    x = left + cursor * PICTURE_SPACING - 3;
    i = (frame >> 4) & 1;
    gSmallFont->SetPos(x, DISPLAY_ART_Y + PICTURE_Y - 34 - i);
    gSmallFont->DrawText((const u8 *)"+");
    gSmallFont->SetPos(x, DISPLAY_ART_Y + PICTURE_Y + 23 + i);
    gSmallFont->DrawText((const u8 *)"-");

    DrawCentred(gLargeFont, "seed", 2);
    /* the large font: the small one's digits look alike */
    DrawCentred(gLargeFont, (const char *)seedText, 88);
    DrawCentred(gSmallFont, shuffleLevels ? "L levels: shuffled" : "L levels: original", 105);
    DrawCentred(gSmallFont, "select: random seed", 115);
    DrawCentred(gSmallFont, "R play without a seed", 125);
    DrawCentred(gSmallFont, "A play   B back", 135);
    gSmallFont->SetPos(DISPLAY_ART_X + 150, DISPLAY_ART_Y + 151);
    gSmallFont->DrawText((const u8 *)"logic");
    gLargeFont->SetPos(DISPLAY_ART_X + 190, DISPLAY_ART_Y + 143);
    gLargeFont->DrawText(logicText);
    gOamBuffer->HideUnused();
    frame++;
}

void SeedScreen::CommitFrame()
{
    FrameLimiter::WaitForVBlank();
    gPaletteCache->Upload();
    gOamBuffer->Commit();
    VramDmaQueue::Flush();
    *(vu16 *)REG_ADDR_BG0HOFS = frame >> 3;
    BACKDROP_COLOR = 0;
    *(vu32 *)REG_ADDR_BLDCNT = blend.raw;
    *(vu16 *)REG_ADDR_BLDY = bldy.evy;
    *(vu16 *)REG_ADDR_DISPCNT = dispcnt.raw;
}

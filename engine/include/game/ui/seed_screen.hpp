#ifndef GUARD_SEED_SCREEN_HPP
#define GUARD_SEED_SCREEN_HPP

/* Archipelago support: the in-game seeds' pictures and the screen that
 * enters one (docs/archipelago.md, "In-game seeds"). Solo mode only. */

#include "engine/gfx/graphics_package.hpp"
#include "game/entities/sprite_obj.hpp"

extern "C" {
#include "engine/gfx/gfx.h"
#include "game/archipelago/ap_state.h"
}

namespace Game
{
namespace Ui
{

/* A seed as eight pictures, four bits each, the highest first. */
class SeedPictures
{
public:
    enum { COUNT = 8, KINDS = 16 };

    Game::Entities::UiSprite *icons[COUNT];

    SeedPictures();
    ~SeedPictures();
    /* Shows `seed`. The palettes aren't taken yet: AssignPalettes. */
    void Set(u32 seed);
    void AssignPalettes();
    /* Draws picture `i` around (x, y), at half size if `half`. */
    void DrawAt(s32 i, s32 x, s32 y, s32 half);
};

/* The seed screen, between "new game" and the game: a seed as pictures, over
 * the power dialog's sky. */
class SeedScreen
{
public:
    enum { RESULT_BACK, RESULT_SEED, RESULT_NO_SEED };

    Engine::Gfx::BgSetup bg;
    SeedPictures pictures;
    union blend blend;
    struct bldy bldy;
    union dispcnt dispcnt;
    u32 frame;
    u32 seed;
    s32 cursor;
    s32 shuffleLevels;
    u8 seedText[9];
    u8 logicText[5];

    SeedScreen();
    /* Runs it to the end and sets the game up as chosen (ApStartSeed);
     * whether to start the game (0: back to the title). */
    static s32 Run();
    s32 Loop();
    void SetSeed(u32 value);
    void Draw();
    void CommitFrame();
};

} // namespace Ui
} // namespace Game

#endif /* GUARD_SEED_SCREEN_HPP */

#!/usr/bin/env python3
"""The Archipelago boot test (docs/archipelago.md): plays the ROM in
headless mGBA (tools/boottest.py's driver) and checks the split between
the local progress (the locations) and the received items. Run it in the
tree's root after `make`:

    python3 tools/ap_boottest.py [--script NAME ...] [--out LOG.json]

Each script boots a fresh copy of the ROM with no save:

- block: at the level select, the shared block at 0x0203FF00 has its
  magic, version 2, the logic's id, the ready and in-game status bits,
  nothing received and no seed (Archipelago mode has no seed screen), and
  the tables in use at 0x0203FC00 are the ROM's gApConfig;
- gate: world 1's five levels cleared *locally* (their crystal bits poked
  into the save block) don't show the boss entry; received crystals
  (recv.crystals = 5, poked into the shared block) do, once the page is
  laid out again;
- boss: Dingodile, beaten (the room exit poked, as the power pickup does):
  its location (locations[20] bit 6) and its local power bit (localFlags
  bit 5) are set, while the power is *not* received (recv.items stays 0);
- crystal: Jungle Jam with the crystal picked up (its bit poked into the
  level's progress word), then won (room exits poked until the level
  select): the crystal location (locations[0] bit 0) is set, the received
  crystal count stays 0;
- solo: a copy of the ROM patched (tools/ap_config.py) to solo mode, with
  slots 0 and 7 of the level order swapped and Just Hangin's crystal
  (location 56) rewarding the double jump, played without a seed (R on
  the seed screen): a new game's cursor stays on
  world 1 (Jungle Jam's new slot is on world 2, not open), and A on its
  first entry starts Just Hangin' (level 7); its crystal, won, sets
  locations[7] bit 0 and the game itself gives the double jump
  (recv.items bit 7), not a crystal;
- seed: solo mode, a seed put together on the seed screen: the tables in
  use are the ones tools/ap_seed.py makes of it; Dingodile beaten (poked)
  and the game saved, the tables wiped and the slot loaded: the same
  tables again, and Dingodile's item received. A slot of another logic
  (its id poked) isn't loaded. Prints how long the generator took;
- client: Archipelago mode played as a client would: before the level
  select it writes the tables in RAM (slots 0 and 7 swapped, world 1's boss
  at 2 crystals) and the received half (2 crystals, a tag in
  receivedIndex): the boss shows and the first entry starts Just Hangin'.
  A game saved with a local crystal, then loaded over another tag and other
  items: the saved ones are back with the crystal's location, and the
  client's tables are untouched;
- goal: Neo Cortex beaten (exits poked) with nothing received: locations[23]
  bit 6, still set back at the level select after the credits, and no
  Mega-Mix;
- megamix: the same with every item received: Mega-Mix follows, and
  locations[24] bit 6 is set too;
- display: a copy patched so that Jungle Jam's locations hold other items:
  the level select's five icons have those items' art; the crystal's
  pickup is a platinum relic in its own palette, and touching it still
  sets the crystal's bit.

Exits 1 if a check fails. mGBA's SDL frontend `mgba` must be on PATH; it
listens on boottest.py's fixed GDB port, so run one at a time.
"""
import argparse
import json
import struct
import sys

sys.path.insert(0, "tools")
import ap_logic  # noqa: E402
import ap_seed  # noqa: E402
import boottest as B  # noqa: E402

KEY_A, KEY_UP, KEY_DOWN = B.KEY_A, B.KEY_UP, B.KEY_DOWN


def _mgba_09_pc_fix():
    """mGBA 0.9.x (Ubuntu's mgba-sdl) reports the PC of a Thumb breakpoint
    stop 2 bytes past the breakpoint; boottest.py expects 0.10's exact
    address. Map such a PC back onto its breakpoint."""
    bp, reg = B.Gdb.bp, B.Gdb.reg

    def bp_rec(self, addr, on=True):
        bps = self.__dict__.setdefault("_bps", set())
        (bps.add if on else bps.discard)(addr)
        return bp(self, addr, on)

    def reg_fix(self, n):
        v = reg(self, n)
        if n == 15:
            bps = self.__dict__.get("_bps", set())
            if (v & ~1) not in bps and ((v & ~1) - 2) in bps:
                v -= 2
        return v
    B.Gdb.bp, B.Gdb.reg = bp_rec, reg_fix


_mgba_09_pc_fix()

AP = 0x0203FF00  # gApState (ap_state.h)
AP_MAGIC = b"CXSAP01\0"
AP_TABLE, AP_TABLE_SIZE = 0x0203FC00, 0x234  # gApTable, a copy of gApConfig
AP_SEED, AP_SEED_INFO, AP_SEED_TRIES, AP_LOGIC_ID = 0x38, 0x3C, 0x3D, 0x3E
AP_VERSION, AP_STATUS, AP_RECV, AP_LOCAL_FLAGS, AP_LOCATIONS = 0x08, 0x09, 0x0C, 0x14, 0x18
RECV_CRYSTALS, RECV_ITEMS = AP_RECV + 2, AP_RECV + 7

LS_LAST_INDEX, LS_WORLD, LS_SAVE = 0x04, 0x0C, 0x9C  # LevelSelect (level_select.hpp)
PROGRESS_FLAGS, PROGRESS_LEVELS = 2, 4  # GameProgress
LEVEL_STATE_PROGRESS = 0  # LevelState::progress, the head of the level state
FLAG_SUPER_BODY_SLAM = 0x20
LEVEL_JUNGLE_JAM, LEVEL_DINGODILE = 0, 20


def u32(g, addr):
    return struct.unpack("<I", g.read(addr, 4))[0]


def event(st, *e):
    st.events.append([st.frame] + list(e))


def ap_block(st, tag):
    def read(g):
        d = g.read(AP, 0x40)
        event(st, "Ap", tag, {
            "magic": d[0:8].hex(), "version": d[AP_VERSION], "status": d[AP_STATUS],
            "recv": d[AP_RECV:AP_RECV + 8].hex(), "localFlags": d[AP_LOCAL_FLAGS],
            "locations": list(d[AP_LOCATIONS:AP_LOCATIONS + 25]),
            "seed": struct.unpack_from("<I", d, AP_SEED)[0], "seedInfo": d[AP_SEED_INFO],
            "seedTries": d[AP_SEED_TRIES], "logicId": struct.unpack_from("<H", d, AP_LOGIC_ID)[0]})
    return read


def to_level_select(st):
    yield from B.until_song(st, B.SONG_WARP_ROOM)
    yield from B.wait(90)


def press(keys, after=100):
    yield from B.wait(4, keys)
    yield from B.wait(after)


def until_level_select(st, poke_exit, limit=4000, start_too=False):
    """Pokes the room exit every 60 frames and presses A (and Start, which
    the dialog after a boss waits for) through dialogs and cutscenes until the level select's song plays."""
    start = len(st.events)
    for i in range(limit):
        if any(e[1] == "PlaySong" and e[2] == B.SONG_WARP_ROOM for e in st.events[start:]):
            return
        if i % 60 == 30:
            st.actions.append(poke_exit)
        yield (B.KEY_START if start_too else 0, 0, KEY_A, 0)[(i // 4) % 4] if i > 120 else 0
    raise RuntimeError("never back at the level select")


def table(st, tag):
    def read(g):
        event(st, "Table", tag, g.read(AP_TABLE, AP_TABLE_SIZE).hex())
    return read


def to_seed_screen(st):
    """Its song is the level select's; it reads keys once it has faded in."""
    yield from B.until_song(st, B.SONG_WARP_ROOM)
    yield from B.wait(8)


def script_block(st, syms):
    yield from to_level_select(st)
    st.actions.append(table(st, "level select"))
    st.actions.append(ap_block(st, "level select"))
    yield from B.wait(2)


def script_gate(st, syms):
    def select(g):
        return u32(g, syms["gLevelSelect"])

    def page(tag):
        def read(g):
            ls = select(g)
            event(st, "Page", tag, {"world": u32(g, ls + LS_WORLD), "last_index": u32(g, ls + LS_LAST_INDEX)})
        return read

    def clear_world1_locally(g):
        save = u32(g, select(g) + LS_SAVE)
        for lv in range(5):
            a = save + PROGRESS_LEVELS + 4 * lv
            g.write(a, struct.pack("<I", u32(g, a) | 1))
        # the next page opens with the local boss bit, so the page can be
        # turned and turned back (which lays the entries out again)
        g.write(save + PROGRESS_FLAGS, bytes([g.read(save + PROGRESS_FLAGS, 1)[0] | FLAG_SUPER_BODY_SLAM]))
        event(st, "Poke", "world 1 cleared locally")

    def receive_crystals(n):
        def poke(g):
            g.write(AP + RECV_CRYSTALS, bytes([n]))
            event(st, "Poke", "recv.crystals", n)
        return poke

    def turn_to(world, key):
        """Presses `key` until the page is `world`'s: presses are ignored
        while a page settles."""
        def read(g):
            st.world = u32(g, select(g) + LS_WORLD)
        for tries in range(1, 9):
            st.world = None
            yield from press(key, 150)
            st.actions.append(read)
            yield from B.wait(3)
            if st.world == world:
                event(st, "Turned", world, tries)
                yield from B.wait(60)
                return
        raise RuntimeError("the page never turned to world %d" % (world + 1))

    yield from to_level_select(st)
    st.actions.append(page("start"))
    st.actions.append(clear_world1_locally)
    yield from B.wait(4)  # actions run a frame late: sample before the next press
    yield from turn_to(1, KEY_UP)
    yield from turn_to(0, KEY_DOWN)
    st.actions.append(page("local crystals only"))
    st.actions.append(receive_crystals(4))
    yield from B.wait(4)  # actions run a frame late: sample before the next press
    yield from turn_to(1, KEY_UP)
    yield from turn_to(0, KEY_DOWN)
    st.actions.append(page("4 received"))
    st.actions.append(receive_crystals(5))
    yield from B.wait(4)  # actions run a frame late: sample before the next press
    yield from turn_to(1, KEY_UP)
    yield from turn_to(0, KEY_DOWN)
    st.actions.append(page("5 received"))
    yield from B.wait(2)


def exit_room(syms, st):
    def poke(g):
        g.write(syms["gRoomExitRequested"], b"\1")
    return poke


def script_boss(st, syms):
    yield from to_level_select(st)
    st.level = LEVEL_DINGODILE
    yield from press(KEY_A, 300)
    yield from until_level_select(st, exit_room(syms, st), start_too=True)
    yield from B.wait(60)
    st.actions.append(ap_block(st, "after Dingodile"))
    yield from B.wait(2)


def script_crystal(st, syms):
    def pick_crystal(g):
        ls = u32(g, syms["gLevelState"])
        a = ls + LEVEL_STATE_PROGRESS + PROGRESS_LEVELS + 4 * LEVEL_JUNGLE_JAM
        g.write(a, struct.pack("<I", u32(g, a) | 1))
        event(st, "Poke", "jungle jam crystal picked up")

    yield from to_level_select(st)
    st.level = LEVEL_JUNGLE_JAM
    yield from press(KEY_A, 300)
    st.actions.append(pick_crystal)
    yield from B.wait(2)
    yield from until_level_select(st, exit_room(syms, st))
    yield from B.wait(60)
    st.actions.append(ap_block(st, "after Jungle Jam"))
    yield from B.wait(2)


LEVEL_JUST_HANGIN = 7
SOLO_PATCH = ["--solo", "--order", "7,1,2,3,4,5,6,0,8,9,10,11,12,13,14,15,16,17,18,19",
              "--reward", "56=13", "--reward", "0=0"]


def script_solo(st, syms):
    def pick_crystal(g):
        ls = u32(g, syms["gLevelState"])
        a = ls + LEVEL_STATE_PROGRESS + PROGRESS_LEVELS + 4 * LEVEL_JUST_HANGIN
        g.write(a, struct.pack("<I", u32(g, a) | 1))
        event(st, "Poke", "just hangin' crystal picked up")

    yield from to_seed_screen(st)
    yield from press(B.KEY_R, 4)
    yield from to_level_select(st)
    st.actions.append(ap_block(st, "solo level select"))
    yield from press(KEY_A, 300)  # the first entry, no override
    st.actions.append(pick_crystal)
    yield from B.wait(2)
    yield from until_level_select(st, exit_room(syms, st))
    yield from B.wait(60)
    st.actions.append(ap_block(st, "after Just Hangin'"))
    yield from B.wait(2)


LOCATION_DINGODILE = LEVEL_DINGODILE * 8 + 6
MENU_STATE, MENU_CART_SAVE = 0x0C, 0x8C  # SaveMenu (save_menu.hpp)
MENU_MAIN, MENU_LOAD, MENU_SAVE = 0, 1, 5
SAVE_SPARE = 0x1C0  # SaveData::unused_1c0: slot 0's recv, its receivedIndex first


def script_seed(st, syms):
    def beat_dingodile(g):
        a = u32(g, u32(g, syms["gLevelSelect"]) + LS_SAVE) + PROGRESS_FLAGS
        g.write(a, bytes([g.read(a, 1)[0] | FLAG_SUPER_BODY_SLAM]))
        event(st, "Poke", "Dingodile beaten")

    def wipe(g):
        for i in range(0, AP_TABLE_SIZE, 4):  # mGBA refuses a long write
            g.write(AP_TABLE + i, b"\0" * 4)
        for i in range(AP_RECV, AP_LOGIC_ID, 2):
            g.write(AP + i, b"\0" * 2)
        event(st, "Poke", "the tables, items, locations and seed wiped")

    def other_logic(g):
        a = u32(g, u32(g, syms["gSaveMenu"]) + MENU_CART_SAVE) + SAVE_SPARE
        g.write(a, bytes([g.read(a, 1)[0] ^ 1]))
        event(st, "Poke", "the slot's logic id, one bit")

    def menu(tag):
        def read(g):
            event(st, "Menu", tag, u32(g, u32(g, syms["gSaveMenu"]) + MENU_STATE))
        return read

    def act(action):  # actions run a frame late
        st.actions.append(action)
        yield from B.wait(4)

    def open_menu():
        yield from press(B.KEY_START, 150)

    yield from to_seed_screen(st)
    for key in (B.KEY_SELECT, B.KEY_UP, B.KEY_RIGHT, B.KEY_DOWN, B.KEY_LEFT, B.KEY_LEFT, B.KEY_UP, B.KEY_L, B.KEY_L):
        yield from press(key, 6)
    yield from press(KEY_A, 4)
    yield from to_level_select(st)
    yield from act(ap_block(st, "seeded"))
    yield from act(table(st, "seeded"))
    yield from act(beat_dingodile)
    yield from open_menu()
    yield from act(menu("open"))
    yield from press(KEY_DOWN, 12)
    yield from press(KEY_DOWN, 12)
    yield from press(KEY_A, 20)
    yield from act(menu("save"))
    yield from press(KEY_A, 120)  # into slot 1
    yield from act(menu("saved"))
    yield from press(B.KEY_B, 200)  # from the options back to the level select
    yield from act(wipe)
    yield from open_menu()  # reads the cartridge again
    yield from act(other_logic)
    yield from press(KEY_A, 20)
    yield from press(KEY_A, 60)
    yield from act(menu("other logic"))
    yield from act(ap_block(st, "other logic"))
    yield from act(other_logic)
    yield from press(KEY_A, 200)
    yield from act(ap_block(st, "loaded"))
    yield from act(table(st, "loaded"))


CLIENT_ORDER = [7, 1, 2, 3, 4, 5, 6, 0] + list(range(8, 20))
CLIENT_RECV = struct.pack("<H6B", 0xA55A, 2, 0, 0, 0, 0, 0x80)
OTHER_RECV = struct.pack("<H6B", 0x1234, 9, 1, 1, 1, 1, 0x0F)
EVERYTHING = struct.pack("<H6B", 1, 20, 24, 20, 20, 20, 0xFF)


def write_recv(st, recv):
    def poke(g):
        for i in range(0, 8, 4):
            g.write(AP + AP_RECV + i, recv[i:i + 4])
        event(st, "Poke", "recv", recv.hex())
    return poke


def script_client(st, syms):
    def tables(g):
        event(st, "Magic", g.read(AP, 8).hex(), g.read(AP + AP_STATUS, 1)[0])
        g.write(AP_TABLE + 0x0C, bytes([2, 10, 15, 20]))
        for i in range(0, 20, 4):
            g.write(AP_TABLE + 0x10 + i, bytes(CLIENT_ORDER[i:i + 4]))

    def page(g):
        ls = u32(g, syms["gLevelSelect"])
        event(st, "Page", "start", {"world": u32(g, ls + LS_WORLD), "last_index": u32(g, ls + LS_LAST_INDEX)})

    def crystal(g):
        a = u32(g, u32(g, syms["gLevelSelect"]) + LS_SAVE) + PROGRESS_LEVELS + 4 * 3
        g.write(a, struct.pack("<I", u32(g, a) | 1))
        event(st, "Poke", "Frostbite Cavern's crystal, locally")

    def act(action):  # actions run a frame late
        st.actions.append(action)
        yield from B.wait(4)

    yield from B.wait(20)  # the legal notice, or the title
    yield from act(tables)
    yield from act(write_recv(st, CLIENT_RECV))
    yield from to_level_select(st)
    yield from act(page)
    yield from act(ap_block(st, "started"))
    yield from act(crystal)
    yield from press(B.KEY_START, 150)
    yield from press(KEY_DOWN, 12)
    yield from press(KEY_DOWN, 12)
    yield from press(KEY_A, 20)
    yield from press(KEY_A, 120)  # into slot 1
    yield from press(B.KEY_B, 200)
    yield from act(write_recv(st, OTHER_RECV))
    yield from press(B.KEY_START, 150)
    yield from press(KEY_A, 20)
    yield from press(KEY_A, 200)
    yield from act(ap_block(st, "loaded"))
    yield from act(table(st, "loaded"))
    yield from press(KEY_A, 300)


def script_goal(st, syms, recv=None):
    yield from to_level_select(st)
    if recv:
        st.actions.append(write_recv(st, recv))
        yield from B.wait(4)
    st.level = LEVEL_DINGODILE + 3
    yield from press(KEY_A, 300)
    yield from until_level_select(st, exit_room(syms, st), limit=30000, start_too=True)
    yield from B.wait(60)
    st.actions.append(ap_block(st, "after the credits"))
    yield from B.wait(4)


def script_megamix(st, syms):
    yield from script_goal(st, syms, EVERYTHING)


# Jungle Jam's locations as other items: its crystal a platinum relic, its
# crate gem another player's, its relics a crystal, Tornado Spin, nothing
DISPLAY_PATCH = ["--ap", "--display", "0=5", "--display", "1=14", "--display", "3=1",
                 "--display", "4=12", "--display", "5=0"]
JUNGLE_JAM_CRYSTAL = (3410, 253)  # games/xs/data/levels/jungle_jam/main/room.json
EVENT_CRYSTAL = 27
LS_SPRITES, LS_PLATINUM = 0x40, 0xAC
SPRITE_KIND, SPRITE_BANK, SPRITE_PALETTE, SPRITE_TAG = 0x0A, 0x20, 0x29, 0x2D


def script_display(st, syms):
    """The items shown on the level select and by a pickup: each sprite's
    [bank, animation], and whether the pickup has its item's palette."""
    def art(g, sprite):
        return [(u32(g, sprite + SPRITE_BANK) - syms["gSpriteBanks"]) // 12, g.read(sprite + SPRITE_TAG, 1)[0]]

    def panel(g):
        ls = u32(g, syms["gLevelSelect"])
        icons = [u32(g, ls + LS_SPRITES + 4 * i) for i in (2, 3, 5, 6)] + [u32(g, ls + LS_PLATINUM)]
        event(st, "Panel", [art(g, s) for s in icons])

    def pickup(tag):
        def read(g):
            parts = u32(g, syms["gTouchableList"])
            n, items = u32(g, parts + 4), u32(g, parts + 0x0C)
            found = []
            for i in range(n):
                s = u32(g, items + 4 * i)
                if g.read(s + SPRITE_KIND, 1)[0] != EVENT_CRYSTAL:
                    continue
                bank, anim = art(g, s)
                palette = g.read(u32(g, u32(g, s + SPRITE_BANK)) + 0x1C * anim + 0x14, 1)[0]
                slot = g.read(u32(g, u32(g, syms["gPaletteCache"]) + 8) + palette, 1)[0]
                found.append([bank, anim, slot == g.read(s + SPRITE_PALETTE, 1)[0] & 15])
            progress = u32(g, syms["gLevelState"]) + LEVEL_STATE_PROGRESS + PROGRESS_LEVELS
            event(st, "Pickup", tag, {"art": found, "crystal": u32(g, progress) & 1})
        return read

    def move(x, y):
        def poke(g):
            g.write(u32(g, syms["gPlayer"]), struct.pack("<ii", x << 8, y << 8))
        return poke

    yield from to_level_select(st)
    st.actions.append(panel)
    yield from B.wait(4)  # read before A leaves the level select
    st.level = LEVEL_JUNGLE_JAM
    yield from press(KEY_A, 150)
    st.actions.append(pickup("before"))
    x, y = JUNGLE_JAM_CRYSTAL
    for _ in range(620):  # beside it until the camera is there
        st.actions.append(move(x - 48, y - 6))
        yield 0
    for _ in range(12):
        st.actions.append(move(x, y + 4))
        yield 0
    yield from B.wait(5)
    st.actions.append(pickup("after"))
    yield from B.wait(2)


SCRIPTS = {"display": script_display, "block": script_block, "gate": script_gate, "boss": script_boss, "crystal": script_crystal,
           "solo": script_solo, "seed": script_seed,
           "client": script_client, "goal": script_goal, "megamix": script_megamix}


def check(name, log, rom_table):
    ev = log["events"]

    def kind(k):
        return [e[2:] for e in ev if e[1] == k]
    fails = []

    def need(ok, what):
        if not ok:
            fails.append(what)
    need(log["end"].startswith("done"), "the run ended: %s" % log["end"])
    aps = [e[1] for e in kind("Ap")]
    if name == "block":
        need(len(aps) == 1, "one block sample")
        if aps:
            a = aps[0]
            need(a["magic"] == AP_MAGIC.hex(), "magic CXSAP01")
            need(a["version"] == 2, "version 2")
            need(a["logicId"] == ap_logic.load()["id"], "the id of ap_logic.json's logic")
            need(a["seedInfo"] == a["seed"] == 0, "no seed")
            need(a["status"] & 3 == 3, "status: ready and in game")
            need(a["recv"] == "00" * 8, "nothing received")
        need([e[1] for e in kind("Table")] == [rom_table.hex()], "the tables in use are the ROM's")
    elif name == "gate":
        pages = {e[0]: e[1] for e in kind("Page")}
        need(len(pages) == 4 and all(p["world"] == 0 for p in pages.values()), "every sample is of world 1's page")
        need(pages.get("start", {}).get("last_index") == 4, "start: world 1 shows its 5 levels, no boss")
        need(pages.get("local crystals only", {}).get("last_index") == 4,
             "5 local crystals, none received: still no boss entry")
        need(pages.get("4 received", {}).get("last_index") == 4, "4 crystals received: no boss entry")
        need(pages.get("5 received", {}).get("last_index") == 5, "5 crystals received: the boss entry")
    elif name == "boss":
        need(bool(aps), "a block sample")
        if aps:
            a = aps[0]
            need(a["locations"][LEVEL_DINGODILE] & 0x40, "locations[Dingodile]: cleared (bit 6)")
            need(a["localFlags"] & FLAG_SUPER_BODY_SLAM, "localFlags: Dingodile beaten (super body slam bit)")
            need(a["recv"] == "00" * 8, "the power is not received: recv unchanged")
    elif name == "client":
        blocks = {e[0]: e[1] for e in kind("Ap")}
        need(len(blocks) == 2, "two block samples")
        need([e for e in kind("Magic")] == [[AP_MAGIC.hex(), 1]], "before the title: the block is ready, no game yet")
        need([e[1] for e in kind("Page")] == [{"world": 0, "last_index": 5}], "world 1's boss shows at 2 crystals")
        need(kind("LevelChosen")[-1:] == [[LEVEL_JUST_HANGIN]], "the first entry starts Just Hangin'")
        if len(blocks) == 2:
            a, b = blocks["started"], blocks["loaded"]
            need(a["recv"] == CLIENT_RECV.hex(), "New Game keeps what the client wrote")
            need(a["status"] == 3 and not any(a["locations"]), "in game, nothing checked")
            need(b["recv"] == CLIENT_RECV.hex(), "loaded: the slot's items and tag")
            need([i for i, x in enumerate(b["locations"]) if x] == [3] and b["locations"][3] & 1,
                 "loaded: the saved crystal's location only")
            t = bytes.fromhex(kind("Table")[0][1])
            need(list(t[0x0C:0x24]) == [2, 10, 15, 20] + CLIENT_ORDER, "loaded: the client's tables stay")
    elif name in ("goal", "megamix"):
        need(len(aps) == 1, "a block sample")
        if aps:
            loc = aps[0]["locations"]
            need(loc[23] & 0x40, "locations[Neo Cortex]: beaten")
            need(bool(loc[24] & 0x40) == (name == "megamix"), "locations[Mega-Mix]: %s" % (name == "megamix"))
    elif name == "seed":
        blocks = {e[0]: e[1] for e in kind("Ap")}
        tables = {e[0]: bytes.fromhex(e[1]) for e in kind("Table")}
        menus = {e[0]: e[1] for e in kind("Menu")}
        need(len(blocks) == 3 and len(tables) == 2, "every sample")
        if len(blocks) == 3 and len(tables) == 2:
            a, b = blocks["seeded"], blocks["loaded"]
            logic = ap_logic.load()
            tries, order, rewards = ap_seed.generate(logic, a["seed"])
            t = tables["seeded"]
            need(a["seedInfo"] == 3 and a["seedTries"] == tries, "a seed is in use, levels shuffled, %d tries" % tries)
            need(list(t[0x0C:0x10]) == logic["boss_crystals"], "the logic's boss crystals")
            need(list(t[0x10:0x24]) == order, "ap_seed.py's level order")
            need(all(t[0x24 + i] == rewards.get(i, 0) for i in range(264)), "ap_seed.py's rewards")
            need(menus == {"open": MENU_MAIN, "save": MENU_SAVE, "saved": menus.get("saved"), "other logic": MENU_LOAD},
                 "the save menu went as planned, and refused the slot of another logic: %s" % menus)
            need(blocks["other logic"]["seedInfo"] == 0, "nothing loaded from the slot of another logic")
            need(tables["loaded"] == t, "loaded: the same tables")
            need([b[k] for k in ("seed", "seedInfo", "seedTries")] == [a[k] for k in ("seed", "seedInfo", "seedTries")],
                 "loaded: the same seed")
            need(b["locations"][LEVEL_DINGODILE] & 0x40, "loaded: Dingodile's location")
            item, recv = rewards[LOCATION_DINGODILE], bytes.fromhex(b["recv"])
            need((recv[7] == 1 << item - 6) if item >= 6 else recv[1 + item] == 1, "loaded: its item (%d)" % item)
    elif name == "solo":
        chosen = [e[0] for e in kind("LevelChosen")]
        need(chosen[:1] == [LEVEL_JUST_HANGIN], "the first entry starts Just Hangin' (level 7), not %s" % chosen)
        need(len(aps) == 2, "two block samples")
        if len(aps) == 2:
            need(aps[0]["status"] & 4, "status: solo (bit 2)")
            a = aps[1]
            need(a["locations"][LEVEL_JUST_HANGIN] & 1, "locations[Just Hangin']: the crystal")
            recv = bytes.fromhex(a["recv"])
            need(recv[7] & 0x80, "the game gave the double jump (recv.items bit 7)")
            need(recv[2] == 0, "no crystal given (its reward is the double jump)")
    elif name == "display":
        need(kind("Panel") == [[[[33, 1], [56, 1], [37, 0], [38, 0], [35, 0]]]],
             "the panel: platinum relic, multiworld, crystal, tornado spin, wumpa")
        picks = {e[0]: e[1] for e in kind("Pickup")}
        need(picks.get("before") == {"art": [[33, 1, True]], "crystal": 0},
             "the crystal's pickup is a platinum relic in its own palette")
        need(picks.get("after") == {"art": [], "crystal": 1},
             "touching it collects the level's crystal location")
    elif name == "crystal":
        need(bool(aps), "a block sample")
        if aps:
            a = aps[0]
            need(a["locations"][LEVEL_JUNGLE_JAM] & 1, "locations[Jungle Jam]: the crystal (bit 0)")
            need(a["recv"] == "00" * 8, "the crystal is not received: recv.crystals stays 0")
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", default="crashbandicootxs.gba")
    ap.add_argument("--elf", default="crashbandicootxs.elf")
    ap.add_argument("--script", action="append", choices=sorted(SCRIPTS))
    ap.add_argument("--out")
    ap.add_argument("--timeout", type=float, default=600, help="seconds per script")
    args = ap.parse_args()
    syms, rom = B.read_elf(args.elf)
    level_bp = B.call_return(rom, syms["RunLevelSelect"], syms["LevelSelectLoop"])
    logs, failed = {}, False
    for name in args.script or list(SCRIPTS):
        rom_path, extra = args.rom, {}
        if name in ("solo", "display", "seed"):
            import subprocess
            import tempfile
            rom_path = tempfile.mktemp(suffix=".gba")
            subprocess.run([sys.executable, "tools/ap_config.py", "patch", args.rom, rom_path]
                           + {"solo": SOLO_PATCH, "display": DISPLAY_PATCH, "seed": ["--solo"]}[name], check=True)
        if name in ("solo", "client"):
            # what LevelSelectLoop returned: the level the entry starts
            extra = {level_bp: lambda g: ["LevelChosen", g.reg(0)]}
        if name == "seed":
            def clock(what):
                return lambda g: [what, u32(g, syms["gVBlankCounter"])]
            extra = {syms["ApGenerate"]: clock("Generate"),
                     B.call_return(rom, syms["ApStartSeed"], syms["ApGenerate"]): clock("Generated")}
        log = B.run_script(rom_path, syms, rom, lambda st, f=SCRIPTS[name]: f(st, syms), args.timeout, extra)
        logs[name] = log
        fails = check(name, log, rom(syms["gApConfig"], AP_TABLE_SIZE))
        failed |= bool(fails)
        print("%s: %s (%s s)" % (name, "FAILED" if fails else "OK", log["seconds"]))
        for e in log["events"]:
            if e[1] != "EEPROMWrite":
                print("    frame %d: %s" % (e[0], " ".join(json.dumps(x) for x in e[1:])))
        for f in fails:
            print("  failed: " + f)
    if args.out:
        with open(args.out, "w") as f:
            json.dump(logs, f, indent=1)
    print("archipelago boot test: " + ("FAILED" if failed else "OK"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

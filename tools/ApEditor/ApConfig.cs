using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ApEditor;

/// <summary>
/// The ROM's Archipelago configuration table, gApConfig
/// (engine/include/game/archipelago/ap_state.h, docs/archipelago.md):
/// found in a built ROM by its magic, "CXSAPCFG". tools/ap_config.py
/// reads and writes the same table and the same JSON.
/// </summary>
public sealed class ApConfig
{
    public static readonly byte[] Magic = Encoding.ASCII.GetBytes("CXSAPCFG");
    public const int Version = 1;
    public const int Size = 0x12C;
    const int FlagsOffset = 0x09, BossesOffset = 0x0C, OrderOffset = 0x10, RewardsOffset = 0x24;
    public const int Worlds = 4, LevelsPerWorld = 5, Numbered = 20, RewardSlots = 264;
    const byte SoloFlag = 1;

    public bool Solo { get; set; }
    public byte[] BossCrystals { get; } = new byte[Worlds];
    /// <summary>The level id on each numbered level-select slot (world * 5 + entry).</summary>
    public byte[] LevelOrder { get; } = new byte[Numbered];
    /// <summary>The item each location id gives in solo mode.</summary>
    public byte[] Rewards { get; } = new byte[RewardSlots];

    /// <summary>The table's offset in the ROM; throws if it is missing or not unique.</summary>
    public static int Find(byte[] rom)
    {
        int at = rom.AsSpan().IndexOf(Magic);
        if (at < 0)
            throw new InvalidDataException("This ROM has no Archipelago config table (magic CXSAPCFG). Build the decomp's archipelago branch first.");
        if (rom.AsSpan(at + 1).IndexOf(Magic) >= 0)
            throw new InvalidDataException("This ROM has more than one CXSAPCFG table.");
        if (rom[at + 8] != Version)
            throw new InvalidDataException($"Config table version {rom[at + 8]}; this editor knows version {Version}.");
        return at;
    }

    public static ApConfig FromRom(byte[] rom)
    {
        int at = Find(rom);
        var c = new ApConfig { Solo = (rom[at + FlagsOffset] & SoloFlag) != 0 };
        Array.Copy(rom, at + BossesOffset, c.BossCrystals, 0, Worlds);
        Array.Copy(rom, at + OrderOffset, c.LevelOrder, 0, Numbered);
        Array.Copy(rom, at + RewardsOffset, c.Rewards, 0, RewardSlots);
        return c;
    }

    public void Validate()
    {
        var sorted = LevelOrder.OrderBy(b => b).ToArray();
        for (int i = 0; i < Numbered; i++)
            if (sorted[i] != i)
                throw new InvalidDataException("The level order must use each of the 20 numbered levels exactly once.");
        if (Rewards.Any(r => r >= Items.Names.Length))
            throw new InvalidDataException("A reward is not a known item.");
    }

    /// <summary>Writes the table into a copy of the ROM.</summary>
    public byte[] ApplyTo(byte[] rom)
    {
        Validate();
        var output = (byte[])rom.Clone();
        int at = Find(output);
        output[at + FlagsOffset] = (byte)((output[at + FlagsOffset] & ~SoloFlag) | (Solo ? SoloFlag : 0));
        Array.Copy(BossCrystals, 0, output, at + BossesOffset, Worlds);
        Array.Copy(LevelOrder, 0, output, at + OrderOffset, Numbered);
        Array.Copy(Rewards, 0, output, at + RewardsOffset, RewardSlots);
        return output;
    }

    public string ToJson()
    {
        var rewards = new JsonObject();
        for (int i = 0; i < RewardSlots; i++)
            if (Rewards[i] != 0)
                rewards[i.ToString()] = Rewards[i];
        var o = new JsonObject
        {
            ["solo"] = Solo,
            ["boss_crystals"] = new JsonArray(BossCrystals.Select(b => (JsonNode)(int)b).ToArray()),
            ["level_order"] = new JsonArray(LevelOrder.Select(b => (JsonNode)(int)b).ToArray()),
            ["rewards"] = rewards,
        };
        return o.ToJsonString(new JsonSerializerOptions { WriteIndented = true });
    }

    /// <summary>Applies a JSON config (any subset of the keys) on top of this one.</summary>
    public void LoadJson(string json)
    {
        var o = JsonNode.Parse(json)!.AsObject();
        if (o["solo"] is JsonNode s)
            Solo = s.GetValue<bool>();
        if (o["boss_crystals"] is JsonArray b)
            for (int i = 0; i < Worlds && i < b.Count; i++)
                BossCrystals[i] = (byte)b[i]!.GetValue<int>();
        if (o["level_order"] is JsonArray l)
            for (int i = 0; i < Numbered && i < l.Count; i++)
                LevelOrder[i] = (byte)l[i]!.GetValue<int>();
        if (o["rewards"] is JsonObject r)
        {
            Array.Clear(Rewards);
            foreach (var (k, v) in r)
                Rewards[int.Parse(k)] = (byte)v!.GetValue<int>();
        }
    }
}

public static class Items
{
    /// <summary>AP_ITEM_* (ap_state.h), by id.</summary>
    public static readonly string[] Names =
    {
        "Nothing", "Crystal", "Clear Gem", "Sapphire Relic", "Gold Relic", "Platinum Relic",
        "Red Gem", "Yellow Gem", "Green Gem", "Blue Gem",
        "Turbo Run", "Super Body Slam", "Tornado Spin", "Double Jump",
    };
}

public sealed record LevelInfo(int Id, string Name, int? World, bool Boss, bool Numbered)
{
    public override string ToString() => Name;
}

public sealed record LocationInfo(int Id, int Level, string Name, int DefaultItem);

/// <summary>ap_locations.json (tools/ap_locations.py): the levels and locations.</summary>
public sealed class LocationData
{
    public List<LevelInfo> Levels { get; } = new();
    public List<LocationInfo> Locations { get; } = new();

    public static LocationData Load(string path)
    {
        var o = JsonNode.Parse(File.ReadAllText(path))!.AsObject();
        var d = new LocationData();
        foreach (var l in o["levels"]!.AsArray())
            d.Levels.Add(new LevelInfo(l!["id"]!.GetValue<int>(), l["name"]!.GetValue<string>(),
                l["world"]?.GetValue<int?>(), l["boss"]!.GetValue<bool>(), l["numbered"]!.GetValue<bool>()));
        foreach (var l in o["locations"]!.AsArray())
            d.Locations.Add(new LocationInfo(l!["id"]!.GetValue<int>(), l["level"]!.GetValue<int>(),
                l["name"]!.GetValue<string>(), l["default_item"]!.GetValue<int>()));
        return d;
    }
}

using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

namespace ApEditor;

public abstract class Observable : INotifyPropertyChanged
{
    public event PropertyChangedEventHandler? PropertyChanged;
    protected void Set<T>(ref T field, T value, [CallerMemberName] string? name = null)
    {
        if (EqualityComparer<T>.Default.Equals(field, value))
            return;
        field = value;
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
    }
}

public sealed class OrderSlot : Observable
{
    int levelId;
    public required string Label { get; init; }
    public required IReadOnlyList<LevelInfo> Choices { get; init; }
    public int LevelId { get => levelId; set => Set(ref levelId, value); }
}

public sealed class OrderWorld
{
    public required string Title { get; init; }
    public required List<OrderSlot> Slots { get; init; }
}

public sealed class RewardRow : Observable
{
    int item, shown;
    public required int Id { get; init; }
    public required string Name { get; init; }
    public required int DefaultItem { get; init; }
    public string DefaultName => Items.Names[DefaultItem];
    public string[] ItemNames => Items.Names;
    public int Item { get => item; set => Set(ref item, value); }
    public string[] DisplayNames => Items.DisplayNames;
    public int Shown { get => shown; set => Set(ref shown, value); }
}

public partial class MainWindow : Window
{
    const string DefaultBuildCommand = "wsl.exe -d Ubuntu -- bash /home/short/build_wsl.sh";

    byte[]? baseRom;
    ApConfig? baseConfig;
    LocationData? data;
    readonly List<OrderSlot> slots = new();
    readonly List<RewardRow> rows = new();
    readonly TextBox[] bossBoxes;

    public MainWindow()
    {
        InitializeComponent();
        bossBoxes = new[] { Boss0, Boss1, Boss2, Boss3 };
        DecompDir.Text = FindDecompDir();
        OutputRom.Text = Path.Combine(DecompDir.Text, "build", "ap_test.gba");
        Seed.Text = Random.Shared.Next(1, 100000).ToString();
        Loaded += (_, _) => Reload();
    }

    /// <summary>The decomp folder: the first parent of the program (or the
    /// current folder) with the built ROM and tools/ap_locations.py.</summary>
    static string FindDecompDir()
    {
        foreach (var start in new[] { AppContext.BaseDirectory, Environment.CurrentDirectory })
        {
            for (var d = new DirectoryInfo(start); d != null; d = d.Parent)
                if (File.Exists(Path.Combine(d.FullName, "tools", "ap_locations.py")))
                    return d.FullName;
        }
        return Environment.CurrentDirectory;
    }

    string BaseRomPath => Path.Combine(DecompDir.Text, "crashbandicootxs.gba");
    string LocationsPath => Path.Combine(DecompDir.Text, "ap_locations.json");

    void Print(string line)
    {
        Log.AppendText(line + Environment.NewLine);
        Log.ScrollToEnd();
    }

    // ---- loading ----------------------------------------------------------

    void Reload_Click(object sender, RoutedEventArgs e) => Reload();

    void Reload()
    {
        try
        {
            if (!File.Exists(LocationsPath))
                RunTool("python", "tools/ap_locations.py ap_locations.json");
            data = LocationData.Load(LocationsPath);
            baseRom = File.ReadAllBytes(BaseRomPath);
            baseConfig = ApConfig.FromRom(baseRom);
            int at = ApConfig.Find(baseRom);
            RomInfo.Text = $"Base ROM: {BaseRomPath}\n{baseRom.Length / 1024} KiB, gApConfig at 0x{0x08000000 + at:X8} " +
                           $"(ROM offset 0x{at:X}). The test ROM is a copy of it with this configuration written in.";
            BuildViews();
            ShowConfig(baseConfig);
            Print($"Loaded {BaseRomPath} ({data.Locations.Count} locations).");
        }
        catch (Exception ex)
        {
            baseRom = null;
            Print("Load failed: " + ex.Message);
            RomInfo.Text = "No ROM loaded: " + ex.Message;
        }
    }

    void BuildViews()
    {
        var numbered = data!.Levels.Where(l => l.Numbered).ToList();
        var bosses = data.Levels.Where(l => l.Boss && l.World != null).OrderBy(l => l.World).ToList();
        slots.Clear();
        var worlds = new List<OrderWorld>();
        for (int w = 0; w < ApConfig.Worlds; w++)
        {
            var ws = new List<OrderSlot>();
            for (int i = 0; i < ApConfig.LevelsPerWorld; i++)
            {
                var s = new OrderSlot { Label = $"Slot {w + 1}-{i + 1}", Choices = numbered };
                s.PropertyChanged += (_, _) => UpdateOrderStatus();
                ws.Add(s);
                slots.Add(s);
            }
            string boss = w < bosses.Count ? bosses[w].Name : "?";
            worlds.Add(new OrderWorld { Title = $"World {w + 1} (boss: {boss})", Slots = ws });
        }
        OrderWorlds.ItemsSource = worlds;

        rows.Clear();
        foreach (var l in data.Locations)
            rows.Add(new RewardRow { Id = l.Id, Name = l.Name, DefaultItem = l.DefaultItem });
        foreach (var r in rows)
            r.PropertyChanged += (_, _) => UpdateRewardStatus();
        ApplyRewardFilter();
    }

    void ShowConfig(ApConfig c)
    {
        ModeSolo.IsChecked = c.Solo;
        ModeAp.IsChecked = !c.Solo;
        HideItems.IsChecked = c.HideItems;
        for (int w = 0; w < ApConfig.Worlds; w++)
            bossBoxes[w].Text = c.BossCrystals[w].ToString();
        for (int i = 0; i < slots.Count; i++)
            slots[i].LevelId = c.LevelOrder[i];
        foreach (var r in rows)
        {
            r.Item = c.Rewards[r.Id];
            r.Shown = c.Display[r.Id];
        }
        UpdateOrderStatus();
        UpdateRewardStatus();
    }

    /// <summary>The configuration on screen: the base ROM's, with every
    /// field the editor shows replaced.</summary>
    ApConfig ReadConfig()
    {
        if (baseRom == null)
            throw new InvalidOperationException("No base ROM loaded.");
        var c = ApConfig.FromRom(baseRom);
        c.Solo = ModeSolo.IsChecked == true;
        c.HideItems = HideItems.IsChecked == true;
        for (int w = 0; w < ApConfig.Worlds; w++)
        {
            if (!byte.TryParse(bossBoxes[w].Text, out var v))
                throw new InvalidDataException($"World {w + 1}'s boss crystals: a number 0-255.");
            c.BossCrystals[w] = v;
        }
        for (int i = 0; i < slots.Count; i++)
            c.LevelOrder[i] = (byte)slots[i].LevelId;
        foreach (var r in rows)
        {
            c.Rewards[r.Id] = (byte)r.Item;
            c.Display[r.Id] = (byte)r.Shown;
        }
        c.Validate();
        return c;
    }

    // ---- level order ------------------------------------------------------

    void UpdateOrderStatus()
    {
        var dupes = slots.GroupBy(s => s.LevelId).Where(g => g.Count() > 1).Select(g => g.Key).ToList();
        if (dupes.Count == 0)
            OrderStatus.Text = slots.Select((s, i) => s.LevelId == i).All(b => b) ? "Original order" : "Custom order";
        else
            OrderStatus.Text = "Used more than once: " + string.Join(", ", dupes.Select(id => data!.Levels[id].Name));
        OrderStatus.Foreground = dupes.Count == 0 ? System.Windows.Media.Brushes.Gray : System.Windows.Media.Brushes.Firebrick;
    }

    void ShuffleOrder_Click(object sender, RoutedEventArgs e)
    {
        var ids = Enumerable.Range(0, slots.Count).ToArray();
        new Random(SeedValue()).Shuffle(ids);
        for (int i = 0; i < slots.Count; i++)
            slots[i].LevelId = ids[i];
    }

    void ResetOrder_Click(object sender, RoutedEventArgs e)
    {
        for (int i = 0; i < slots.Count; i++)
            slots[i].LevelId = i;
    }

    // ---- rewards ----------------------------------------------------------

    void RewardFilter_TextChanged(object sender, TextChangedEventArgs e) => ApplyRewardFilter();

    void ApplyRewardFilter()
    {
        var f = RewardFilter.Text.Trim();
        RewardsGrid.ItemsSource = f.Length == 0 ? rows
            : rows.Where(r => r.Name.Contains(f, StringComparison.OrdinalIgnoreCase)
                              || Items.Names[r.Item].Contains(f, StringComparison.OrdinalIgnoreCase)
                              || Items.DisplayNames[r.Shown].Contains(f, StringComparison.OrdinalIgnoreCase)).ToList();
    }

    void UpdateRewardStatus()
    {
        int changed = rows.Count(r => r.Item != r.DefaultItem);
        int shown = rows.Count(r => r.Shown != r.DefaultItem);
        RewardStatus.Text = (changed == 0 ? "Original rewards" : $"{changed} of {rows.Count} rewards changed")
                            + (shown == 0 ? "" : $", {shown} shown items changed");
    }

    int SeedValue() => int.TryParse(Seed.Text, out var s) ? s : 0;

    /// <summary>Shuffles the original items among the locations (no logic:
    /// a shuffle may not be beatable, which is fine for testing).</summary>
    void ShuffleRewards_Click(object sender, RoutedEventArgs e)
    {
        var pool = rows.Select(r => r.DefaultItem).ToArray();
        new Random(SeedValue()).Shuffle(pool);
        for (int i = 0; i < rows.Count; i++)
            rows[i].Item = pool[i];
        Print($"Shuffled the rewards (seed {SeedValue()}).");
    }

    void ResetRewards_Click(object sender, RoutedEventArgs e)
    {
        foreach (var r in rows)
            r.Item = r.DefaultItem;
    }

    void CopyToShown_Click(object sender, RoutedEventArgs e)
    {
        foreach (var r in rows)
            r.Shown = r.Item;
    }

    void ResetShown_Click(object sender, RoutedEventArgs e)
    {
        foreach (var r in rows)
            r.Shown = r.DefaultItem;
    }

    // ---- files ------------------------------------------------------------

    void Defaults_Click(object sender, RoutedEventArgs e)
    {
        if (baseConfig != null)
            ShowConfig(baseConfig);
    }

    void LoadJson_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFileDialog { Filter = "Config JSON|*.json|All files|*.*" };
        if (dlg.ShowDialog(this) != true)
            return;
        try
        {
            var c = ReadConfig();
            c.LoadJson(File.ReadAllText(dlg.FileName));
            ShowConfig(c);
            Print("Loaded " + dlg.FileName);
        }
        catch (Exception ex)
        {
            Print("Load failed: " + ex.Message);
        }
    }

    void SaveJson_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new SaveFileDialog { Filter = "Config JSON|*.json", FileName = "ap_config.json" };
        if (dlg.ShowDialog(this) != true)
            return;
        try
        {
            File.WriteAllText(dlg.FileName, ReadConfig().ToJson());
            Print("Saved " + dlg.FileName);
        }
        catch (Exception ex)
        {
            Print("Save failed: " + ex.Message);
        }
    }

    void BrowseOutput_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new SaveFileDialog { Filter = "GBA ROM|*.gba", FileName = Path.GetFileName(OutputRom.Text) };
        if (dlg.ShowDialog(this) == true)
            OutputRom.Text = dlg.FileName;
    }

    bool WriteRom()
    {
        try
        {
            var c = ReadConfig();
            var output = c.ApplyTo(baseRom!);
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(OutputRom.Text))!);
            File.WriteAllBytes(OutputRom.Text, output);
            Print($"Wrote {OutputRom.Text}: {(c.Solo ? "solo" : "Archipelago")} mode, " +
                  $"{rows.Count(r => r.Item != r.DefaultItem)} rewards changed, order {string.Join(",", c.LevelOrder)}.");
            return true;
        }
        catch (Exception ex)
        {
            Print("Write failed: " + ex.Message);
            return false;
        }
    }

    void WriteRom_Click(object sender, RoutedEventArgs e) => WriteRom();

    void WriteAndOpen_Click(object sender, RoutedEventArgs e)
    {
        if (!WriteRom())
            return;
        try
        {
            Process.Start(new ProcessStartInfo(OutputRom.Text) { UseShellExecute = true });
        }
        catch (Exception ex)
        {
            Print("Open failed (is an emulator set to open .gba files?): " + ex.Message);
        }
    }

    // ---- building ---------------------------------------------------------

    void RunTool(string exe, string args)
    {
        var psi = new ProcessStartInfo(exe, args)
        {
            WorkingDirectory = DecompDir.Text,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        using var p = Process.Start(psi)!;
        Print(p.StandardOutput.ReadToEnd().TrimEnd());
        var err = p.StandardError.ReadToEnd().TrimEnd();
        p.WaitForExit();
        if (p.ExitCode != 0)
            throw new InvalidOperationException($"{exe} {args} failed ({p.ExitCode}): {err}");
    }

    async void Build_Click(object sender, RoutedEventArgs e)
    {
        var cmd = Environment.GetEnvironmentVariable("AP_EDITOR_BUILD") ?? DefaultBuildCommand;
        int space = cmd.IndexOf(' ');
        var psi = new ProcessStartInfo(space < 0 ? cmd : cmd[..space], space < 0 ? "" : cmd[(space + 1)..])
        {
            WorkingDirectory = DecompDir.Text,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
        };
        BuildButton.IsEnabled = false;
        Print("> " + cmd);
        try
        {
            using var p = Process.Start(psi)!;
            p.OutputDataReceived += (_, a) => { if (a.Data != null) Dispatcher.Invoke(() => Print(a.Data)); };
            p.ErrorDataReceived += (_, a) => { if (a.Data != null) Dispatcher.Invoke(() => Print(a.Data)); };
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            await p.WaitForExitAsync();
            Print($"Build finished (exit {p.ExitCode}).");
            if (p.ExitCode == 0)
            {
                var keep = baseRom != null ? ReadConfigOrNull() : null;
                Reload();
                if (keep != null && baseRom != null)
                    ShowConfig(Merge(keep));
            }
        }
        catch (Exception ex)
        {
            Print("Build failed: " + ex.Message);
        }
        finally
        {
            BuildButton.IsEnabled = true;
        }
    }

    ApConfig? ReadConfigOrNull()
    {
        try { return ReadConfig(); } catch { return null; }
    }

    /// <summary>The edits on screen, on top of the freshly built ROM's table.</summary>
    ApConfig Merge(ApConfig edits)
    {
        var c = ApConfig.FromRom(baseRom!);
        c.LoadJson(edits.ToJson());
        return c;
    }
}

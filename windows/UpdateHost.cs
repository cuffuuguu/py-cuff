using System;
using System.IO;
using System.Text;
using System.Threading;
using System.Diagnostics;
using System.Collections.Generic;
using System.Windows.Forms;
using Microsoft.Win32;

// Run only from a staging directory created by the current installation.
class UpdateHost {
    static readonly string stage = new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory).FullName;
    static readonly string home = new DirectoryInfo(stage).Parent.FullName;
    static readonly string unpacked = Path.Combine(stage, "py-cuff-portable");
    static readonly string backup = Path.Combine(stage, "previous");
    static readonly string[] parts = {
        @"bin\py-cuff.exe", @"bin\py-cuff-tui.exe", @"bin\py-cuff-gui.exe",
        "app", "runtime", "README.md", "README.en.md", "RESEARCH.md",
        @"windows\README.md", "Uninstall.exe"
    };
    static readonly string result = Path.Combine(home, "update-result.txt");

    static void Move(string from, string to, string part) {
        string src = Path.Combine(from, part), dst = Path.Combine(to, part);
        if ((File.GetAttributes(src) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Cannot replace a link: " + part);
        Directory.CreateDirectory(Path.GetDirectoryName(dst));
        if (Directory.Exists(src)) Directory.Move(src, dst);
        else File.Move(src, dst);
    }

    static bool Healthy(string version) {
        var info = new ProcessStartInfo(Path.Combine(home, @"bin\py-cuff.exe"), "--version");
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.RedirectStandardOutput = true;
        info.WorkingDirectory = home;
        using (var proc = Process.Start(info)) {
            return proc.WaitForExit(30000) && proc.ExitCode == 0 &&
                   proc.StandardOutput.ReadToEnd().Trim() == "py-cuff " + version;
        }
    }

    static void Restart(int port) {
        if (port == 0) return;
        var info = new ProcessStartInfo(Path.Combine(home, @"bin\py-cuff-gui.exe"),
                                        "--no-browser --port " + port);
        info.WorkingDirectory = home;
        info.UseShellExecute = false;
        Process.Start(info);
    }

    static void Swap(string version) {
        var saved = new Stack<string>();
        var placed = new Stack<string>();
        try {
            foreach (string part in parts) {
                // Allow time for the old console or GUI launcher to release the file.
                for (int i = 0; ; i++) {
                    try { Move(home, backup, part); break; }
                    catch (IOException) { if (i >= 24) throw; Thread.Sleep(250); }
                    catch (UnauthorizedAccessException) { if (i >= 24) throw; Thread.Sleep(250); }
                }
                saved.Push(part);
            }
            foreach (string part in parts) {
                Move(unpacked, home, part);
                placed.Push(part);
            }
            if (!Healthy(version)) throw new IOException("Version check failed");
            if (!File.Exists(Path.Combine(home, "portable.flag"))) {
                using (var key = Registry.CurrentUser.OpenSubKey(
                        @"Software\Microsoft\Windows\CurrentVersion\Uninstall\py-cuff", true)) {
                    if (key != null) key.SetValue("DisplayVersion", version);
                }
            }
        } catch {
            while (placed.Count > 0) Move(home, unpacked, placed.Pop());
            while (saved.Count > 0) Move(backup, home, saved.Pop());
            throw;
        }
    }

    static int Main(string[] args) {
        int pid, port;
        Version version;
        if (args.Length != 3 || !Int32.TryParse(args[0], out pid) || !Version.TryParse(args[1], out version) ||
            !Int32.TryParse(args[2], out port) || port < 0 || port > 65535 ||
            !new DirectoryInfo(stage).Name.StartsWith(".update-") ||
            !File.Exists(Path.Combine(home, @"app\entry.py")) ||
            !File.Exists(Path.Combine(unpacked, "portable.flag"))) return 2;
        try {
            try {
                using (var caller = Process.GetProcessById(pid)) {
                    if (!caller.WaitForExit(90000)) throw new IOException("Close the old py-cuff session and retry.");
                }
            } catch (ArgumentException) { /* already exited */ }
            using (var guard = new FileStream(Path.Combine(home, "update.lock"), FileMode.OpenOrCreate,
                                             FileAccess.ReadWrite, FileShare.None)) {
                Swap(args[1]);
            }
        } catch (Exception ex) {
            File.WriteAllText(result, "ERROR " + ex.Message, new UTF8Encoding(false));
            if (port != 0) Restart(port);
            return 1;
        }
        File.WriteAllText(result, "OK " + args[1], new UTF8Encoding(false));
        try {
            // Delete only files shipped in the previous release, never state, projects or user additions.
            string manifest = Path.Combine(backup, @"app\managed-files.txt");
            if (File.Exists(manifest)) {
                var dirs = new HashSet<string>();
                foreach (string entry in File.ReadAllLines(manifest)) {
                    if (entry.Length == 0 || entry.Contains("..") || Path.IsPathRooted(entry) || entry.Contains(":")) continue;
                    string file = Path.GetFullPath(Path.Combine(backup, entry));
                    if (!file.StartsWith(backup + "\\", StringComparison.OrdinalIgnoreCase)) continue;
                    string dir = Path.GetDirectoryName(file);
                    bool linked = false;
                    while (dir != backup) {
                        if ((File.GetAttributes(dir) & FileAttributes.ReparsePoint) != 0) { linked = true; break; }
                        dirs.Add(dir);
                        dir = Path.GetDirectoryName(dir);
                    }
                    if (!linked) File.Delete(file);
                }
                File.Delete(Path.Combine(backup,"Uninstall.exe"));
                var sorted = new List<string>(dirs);
                sorted.Sort((a,b) => b.Length.CompareTo(a.Length));
                foreach (string d in sorted) {
                    try { Directory.Delete(d); } catch(IOException) {}
                }
                Directory.Delete(backup);
            }
        } catch (Exception) { /* Leaving an old file is safer than deleting unrelated data. */ }
        Restart(port);
        return 0;
    }
}

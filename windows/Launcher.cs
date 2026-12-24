using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("py-cuff")]
[assembly: AssemblyProduct("py-cuff")]
[assembly: AssemblyDescription("Python environment manager for Windows")]
[assembly: AssemblyVersion(Release.Version)]
[assembly: AssemblyFileVersion(Release.Version)]

class Launcher {
    // Windows argv escaping, including paths ending in a backslash.
    static string Quote(string arg) {
        var result = new StringBuilder("\"");
        int slash = 0;
        foreach (char c in arg) {
            if (c == '\\') { ++slash; continue; }
            if (c == '"') {
                result.Append('\\', 2 * slash + 1);
            } else {
                result.Append('\\', slash);
            }
            result.Append(c);
            slash = 0;
        }
        return result.Append('\\', slash * 2).Append('"').ToString();
    }

    static int Main(string[] args) {
        string home = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."));
        string name = Path.GetFileNameWithoutExtension(Assembly.GetExecutingAssembly().Location);
        bool graphical = name == "py-cuff-gui";
        var arguments = new StringBuilder("-I -B -X utf8 ");
        arguments.Append(Quote(Path.Combine(home, @"app\entry.py")));
        if (graphical) arguments.Append(" gui");
        if (name == "py-cuff-tui") arguments.Append(" tui");
        foreach (string arg in args) arguments.Append(' ').Append(Quote(arg));
        var config = new ProcessStartInfo(Path.Combine(home, @"runtime\python\python.exe"), arguments.ToString());
        config.UseShellExecute = false;
        config.CreateNoWindow = graphical;
        config.WorkingDirectory = Environment.CurrentDirectory;
        try {
            using (var child = Process.Start(config)) {
                if (!graphical) Console.CancelKeyPress += (s, e) => { e.Cancel = true; };
                child.WaitForExit();
                if (graphical && child.ExitCode != 0)
                    MessageBox.Show("Unable to start py-cuff. Run py-cuff gui in a terminal for details.", "py-cuff");
                return child.ExitCode;
            }
        } catch (Exception error) {
            if (graphical) MessageBox.Show(error.Message, "py-cuff");
            else Console.Error.WriteLine(error.Message);
            return 1;
        }
    }
}

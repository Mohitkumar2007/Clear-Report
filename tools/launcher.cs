using System;
using System.Diagnostics;
using System.IO;

internal static class Launcher
{
    private static int Main(string[] args)
    {
        string tools = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
        string root = Path.GetFullPath(Path.Combine(tools, ".."));
        string name = Path.GetFileNameWithoutExtension(Process.GetCurrentProcess().MainModule.FileName);
        string script = Path.Combine(root, "scripts", "windows", name + ".ps1");
        if (!File.Exists(script))
        {
            Console.Error.WriteLine("ClearReport launcher script was not found: " + script);
            return 2;
        }

        string powershell = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),
            @"WindowsPowerShell\v1.0\powershell.exe");
        ProcessStartInfo start = new ProcessStartInfo();
        start.FileName = powershell;
        start.WorkingDirectory = root;
        start.UseShellExecute = false;
        start.CreateNoWindow = false;
        start.Arguments = "-NoLogo -NoProfile -ExecutionPolicy Bypass -File " + Quote(script);
        foreach (string arg in args) start.Arguments += " " + Quote(arg);
        try
        {
            using (Process child = Process.Start(start))
            {
                child.WaitForExit();
                return child.ExitCode;
            }
        }
        catch (Exception error)
        {
            Console.Error.WriteLine("Could not run ClearReport command: " + error.Message);
            return 1;
        }
    }

    private static string Quote(string value)
    {
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }
}

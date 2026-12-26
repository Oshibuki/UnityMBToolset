using System;
using System.Diagnostics;
using UnityEngine;
using Debug = UnityEngine.Debug;

/// <summary>
/// Platform-specific desktop integration helper (file manager launcher).
/// Keeps OS executable names (explorer.exe / open / xdg-open) out of business code.
/// </summary>
public static class MBPlatformIntegration
{
    /// <summary>Open a folder in the system file explorer (best effort; never throws).</summary>
    public static void OpenFolder(string path)
    {
        if (string.IsNullOrEmpty(path) || !System.IO.Directory.Exists(path))
            return;

        try
        {
            string launcher;
            string argument = path;

#if UNITY_EDITOR_WIN
            launcher = "explorer.exe";
            argument = path.Replace("/", "\\");
#elif UNITY_EDITOR_OSX
            launcher = "open";
#elif UNITY_EDITOR_LINUX
            launcher = "xdg-open";
#else
            return;
#endif

            var startInfo = new ProcessStartInfo
            {
                FileName = launcher,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            startInfo.ArgumentList.Add(argument);
            Process.Start(startInfo);
        }
        catch (Exception ex)
        {
            Debug.LogWarning($"[MBPlatformIntegration] Could not open folder '{path}' in file manager: {ex.Message}");
        }
    }
}

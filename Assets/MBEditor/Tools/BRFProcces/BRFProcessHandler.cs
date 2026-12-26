
using System.Diagnostics;
using System.IO;
using UnityEngine;
using Debug = UnityEngine.Debug;

public static class BRFProcessHandler
{
    /// <summary>
    /// Executes the openBrf.exe process with the specified arguments.
    /// </summary>
    /// <param name="sourcePath">Path to the source file.</param>
    /// <param name="destinationPath">Path to the destination folder.</param>
    /// <param name="parentFolderName">Name of the parent folder.</param>
    public static void ExecuteBRFProcess(string sourcePath, string destinationPath, string parentFolderName)
    {
        if (string.IsNullOrEmpty(sourcePath) || !Directory.Exists(sourcePath))
        {
            Debug.LogError(sourcePath);
            Debug.LogError("Invalid source path. File does not exist.");
            return;
        }

        if (string.IsNullOrEmpty(destinationPath) || !Directory.Exists(destinationPath))
        {
            Debug.LogError("Invalid destination path. Directory does not exist.");
            return;
        }

        string executablePath = "";
        
        if (!File.Exists(executablePath))
        {
            Debug.LogError("openBrf.exe not found at: " + executablePath);
            return;
        }

        MBProcessResult result = MBProcessRunner.RunPath(
            executablePath, new[] { sourcePath, destinationPath, parentFolderName });

        if (result.Success)
        {
            Debug.Log("BRF Process completed successfully.");
        }
        else
        {
            Debug.LogError("BRF Process failed with error: " + result.ErrorMessage);
        }
    }
}

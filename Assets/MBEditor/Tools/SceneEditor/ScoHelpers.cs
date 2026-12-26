using System.IO;
using UnityEngine;
using Debug = UnityEngine.Debug;

public static class ScoHelpers
{

    /// <summary>
    /// Calls the mab_sco_unpack tool with the provided input SCO path and output directory.
    /// </summary>
    /// <param name="filePath">Path to the .sco file.</param>
    /// <param name="outputDirectory">Path to the output directory where unpacked files will be saved.</param>
    public static void ExtractSco(string filePath, string outputDirectory)
    {
        if (string.IsNullOrEmpty(filePath) || string.IsNullOrEmpty(outputDirectory))
        {
            Debug.LogError("Input file path and output directory must be specified.");
            return;
        }

        if (!File.Exists(filePath))
        {
            Debug.LogError($"File not found: {filePath}");
            return;
        }

        if (!Directory.Exists(outputDirectory))
        {
            Debug.Log($"Output directory does not exist. Creating: {outputDirectory}");
            Directory.CreateDirectory(outputDirectory);
        }

        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.MBScoUnpack);
        if (!resolution.IsAvailable)
        {
            Debug.LogError(resolution.ErrorMessage);
            return;
        }

        var arguments = new[] { filePath, "-o", outputDirectory };
        MBProcessResult result = MBProcessRunner.RunPath(resolution.Path, arguments, null, MBProcessRunner.DefaultTimeoutMs);

        if (!result.Success)
        {
            Debug.LogError(result.ErrorMessage);
            return;
        }

        Debug.Log($"Output: {result.StandardOutput}");
        if (!string.IsNullOrEmpty(result.StandardError))
        {
            Debug.LogError($"Error: {result.StandardError}");
        }
    }
}

using System.Globalization;
using System.IO;
using UnityEditor;
using UnityEngine;
using Debug = UnityEngine.Debug;

public static class DDSProccesHelpers
{
    public static void FixMipmaps(string path, int expectedCount)
    {
        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.TexConv);
        if (!resolution.IsAvailable)
        {
            Debug.LogError(resolution.ErrorMessage);
            return;
        }

        string outputPath = Path.GetDirectoryName(path) ?? "";
        // texconv overwrites the file in place; make sure read-only inputs are writable (Linux-safe best effort).
        MBFileSystemUtil.ClearReadOnlyAttribute(path);
        MBFileSystemUtil.ClearReadOnlyAttribute(Path.Combine(outputPath, Path.GetFileName(path)));
        var arguments = new[]
        {
            "-m", expectedCount.ToString(CultureInfo.InvariantCulture),
            "-keepcoverage", "1.0",
            "-y",
            "-o", outputPath,
            path
        };

        MBProcessResult result = MBProcessRunner.RunPath(
            resolution.Path, arguments, Path.GetDirectoryName(resolution.Path), MBProcessRunner.DefaultTimeoutMs);

        if (!result.Success)
        {
            Debug.LogError($"Failed to fix DDS mipmaps for {Path.GetFileName(path)}: {result.ErrorMessage}");
        }
    }

    /// <summary>
    /// Converts a legacy uncompressed DDS (e.g. L16/R16 skybox or B5G5R5A1) to a
    /// B8G8R8A8_UNORM DDS. Unity's IHV image importer accepts the BGRA8 legacy mask
    /// layout (A8R8G8B8) but rejects RGBA8-masked uncompressed DDS files.
    /// </summary>
    public static void ConvertToBgra8(string path)
    {
        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.TexConv);
        if (!resolution.IsAvailable)
        {
            Debug.LogError(resolution.ErrorMessage);
            return;
        }

        string outputPath = Path.GetDirectoryName(path) ?? "";
        MBFileSystemUtil.ClearReadOnlyAttribute(path);
        MBFileSystemUtil.ClearReadOnlyAttribute(Path.Combine(outputPath, Path.GetFileName(path)));

        var arguments = new[]
        {
            "-f", "B8G8R8A8_UNORM",
            "-y",
            "-o", outputPath,
            path
        };

        MBProcessResult result = MBProcessRunner.RunPath(
            resolution.Path, arguments, Path.GetDirectoryName(resolution.Path), MBProcessRunner.DefaultTimeoutMs);

        if (!result.Success)
        {
            Debug.LogError($"Failed to convert DDS format for {Path.GetFileName(path)}: {result.ErrorMessage}");
        }
    }

    public static void FixDimensions(string path, int width, int height)
    {
        MBToolResolution resolution = MBToolResolver.Resolve(MBTool.TexConv);
        if (!resolution.IsAvailable)
        {
            Debug.LogError(resolution.ErrorMessage);
            return;
        }

        // Ensure dimensions are multiples of 4 (required for DXT/BC formats)
        int fixedWidth = (width + 3) & ~3; // Round up to nearest multiple of 4
        int fixedHeight = (height + 3) & ~3; // Round up to nearest multiple of 4

        if (fixedWidth == width && fixedHeight == height)
        {
            Debug.Log($"Dimensions are already valid for {Path.GetFileName(path)}: {width}x{height}");
            return;
        }

        Debug.LogWarning(
            $"Fixing dimensions for {Path.GetFileName(path)}: {width}x{height} -> {fixedWidth}x{fixedHeight}");

        string outputPath = Path.GetDirectoryName(path) ?? "";
        MBFileSystemUtil.ClearReadOnlyAttribute(path);
        MBFileSystemUtil.ClearReadOnlyAttribute(Path.Combine(outputPath, Path.GetFileName(path)));

        var arguments = new[]
        {
            "-w", fixedWidth.ToString(CultureInfo.InvariantCulture),
            "-h", fixedHeight.ToString(CultureInfo.InvariantCulture),
            "-keepcoverage", "1.0",
            "-y",
            "-o", outputPath,
            path
        };

        MBProcessResult result = MBProcessRunner.RunPath(
            resolution.Path, arguments, Path.GetDirectoryName(resolution.Path), MBProcessRunner.DefaultTimeoutMs);

        if (result.Success)
        {
            Debug.Log(
                $"DDS texture dimensions fixed: {Path.GetFileName(path)} (Dimensions: {fixedWidth}x{fixedHeight})");
        }
        else
        {
            Debug.LogError($"Failed to fix DDS dimensions for {Path.GetFileName(path)}: {result.ErrorMessage}");
        }
    }
}

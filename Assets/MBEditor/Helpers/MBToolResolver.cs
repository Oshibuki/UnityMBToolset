using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public enum MBPlatform
{
    Windows,
    Linux,
    MacOS
}

public enum MBTool
{
    TexConv,
    MBDataJsonConverter,
    MsConverter,
    MBScoUnpack,
    MBScoRepack,
    TerrainGenerator,
    BrfSync
}

public enum MBToolStatus
{
    Available,
    Missing,
    NotExecutable
}

public sealed class MBToolResolution
{
    public MBTool Tool { get; set; }
    public MBPlatform Platform { get; set; }
    public string DisplayName { get; set; }
    public string Path { get; set; }
    public MBToolStatus Status { get; set; }
    public string ErrorMessage { get; set; }

    public bool IsAvailable => Status == MBToolStatus.Available;

    public string StatusText
    {
        get
        {
            switch (Status)
            {
                case MBToolStatus.Available: return "Available";
                case MBToolStatus.NotExecutable: return "Not executable";
                default: return "Missing";
            }
        }
    }
}

/// <summary>
/// Resolves external tool paths per platform.
/// Windows keeps the legacy ExternalTools/<...>/*.exe layout unchanged.
/// Linux resolves to ExternalTools/linux/<tool> and validates the executable bit.
/// The ExternalTools root can be overridden with the MBTOOLSET_TOOLS_DIR environment variable.
/// </summary>
public static class MBToolResolver
{
    public const string ToolsRootEnvironmentVariable = "MBTOOLSET_TOOLS_DIR";
    public const string ExternalToolsRelativePath = "MBEditor/ExternalTools";
    public const string LinuxToolsSubdirectory = "linux";
    public const string MacToolsSubdirectory = "macos";

    public static readonly MBTool[] AllTools =
    {
        MBTool.TexConv,
        MBTool.MBDataJsonConverter,
        MBTool.MsConverter,
        MBTool.MBScoUnpack,
        MBTool.MBScoRepack,
        MBTool.TerrainGenerator,
        MBTool.BrfSync
    };

    public static readonly MBTool[] RuntimeToolGroups =
    {
        MBTool.TexConv,
        MBTool.BrfSync,
        MBTool.MsConverter,
        MBTool.MBScoUnpack,
        MBTool.MBScoRepack,
        MBTool.TerrainGenerator
    };

    public static MBPlatform CurrentPlatform
    {
        get
        {
#if UNITY_EDITOR_WIN
            return MBPlatform.Windows;
#elif UNITY_EDITOR_OSX
            return MBPlatform.MacOS;
#elif UNITY_EDITOR_LINUX
            return MBPlatform.Linux;
#else
            if (Application.platform == RuntimePlatform.WindowsEditor || Application.platform == RuntimePlatform.WindowsPlayer)
                return MBPlatform.Windows;
            if (Application.platform == RuntimePlatform.OSXEditor || Application.platform == RuntimePlatform.OSXPlayer)
                return MBPlatform.MacOS;
            return MBPlatform.Linux;
#endif
        }
    }

    public static string DefaultToolsRoot
    {
        get { return Application.dataPath + "/" + ExternalToolsRelativePath; }
    }

    public static string ToolsRoot
    {
        get
        {
            string overrideRoot = Environment.GetEnvironmentVariable(ToolsRootEnvironmentVariable);
            if (!string.IsNullOrEmpty(overrideRoot))
                return overrideRoot;
            return DefaultToolsRoot;
        }
    }

    public static string GetDisplayName(MBTool tool)
    {
        switch (tool)
        {
            case MBTool.TexConv: return "texconv";
            case MBTool.MBDataJsonConverter: return "mb_data_to_json";
            case MBTool.MsConverter: return "ms_converter";
            case MBTool.MBScoUnpack: return "mab_sco_unpack";
            case MBTool.MBScoRepack: return "mab_sco_repack";
            case MBTool.TerrainGenerator: return "TerrainGenerator";
            case MBTool.BrfSync: return "brf_sync";
            default: return tool.ToString();
        }
    }

    public static string GetRelativeToolPath(MBTool tool, MBPlatform platform)
    {
        if (platform == MBPlatform.Windows)
        {
            switch (tool)
            {
                case MBTool.TexConv: return "texconv.exe";
                case MBTool.MBDataJsonConverter: return "mb_data_to_json.exe";
                case MBTool.MsConverter: return "Converters/ms_converter.exe";
                case MBTool.MBScoUnpack: return "MabScoTools/mab_sco_unpack.exe";
                case MBTool.MBScoRepack: return "MabScoTools/mab_sco_repack.exe";
                case MBTool.TerrainGenerator: return "TerrainGenerator/TerrainGenerator.exe";
                case MBTool.BrfSync: return "BrfSync/brf_sync.exe";
                default: return tool + ".exe";
            }
        }

        string subdirectory = platform == MBPlatform.MacOS ? MacToolsSubdirectory : LinuxToolsSubdirectory;
        return subdirectory + "/" + GetLinuxToolFileName(tool);
    }

    private static string GetLinuxToolFileName(MBTool tool)
    {
        switch (tool)
        {
            case MBTool.TexConv: return "texconv";
            case MBTool.MBDataJsonConverter: return "mb_data_to_json";
            case MBTool.MsConverter: return "ms_converter";
            case MBTool.MBScoUnpack: return "mab_sco_unpack";
            case MBTool.MBScoRepack: return "mab_sco_repack";
            case MBTool.TerrainGenerator: return "TerrainGenerator";
            case MBTool.BrfSync: return "brf_sync";
            default: return tool.ToString();
        }
    }

    public static string ResolvePath(MBTool tool, MBPlatform platform, string toolsRoot)
    {
        string root = (toolsRoot ?? string.Empty).Replace('\\', '/').TrimEnd('/');
        return root + "/" + GetRelativeToolPath(tool, platform);
    }

    public static MBToolResolution Resolve(MBTool tool, MBPlatform? platformOverride = null, string toolsRootOverride = null)
    {
        MBPlatform platform = platformOverride ?? CurrentPlatform;
        string root = string.IsNullOrEmpty(toolsRootOverride) ? ToolsRoot : toolsRootOverride;

        var resolution = new MBToolResolution
        {
            Tool = tool,
            Platform = platform,
            DisplayName = GetDisplayName(tool),
            Path = ResolvePath(tool, platform, root)
        };

        if (!File.Exists(resolution.Path))
        {
            resolution.Status = MBToolStatus.Missing;
            if (platform == MBPlatform.Windows)
            {
                resolution.ErrorMessage = $"{resolution.DisplayName} tool not found at: {resolution.Path}";
            }
            else
            {
                string platformName = platform == MBPlatform.MacOS ? "macOS" : "Linux";
                string subdirectory = platform == MBPlatform.MacOS ? MacToolsSubdirectory : LinuxToolsSubdirectory;
                resolution.ErrorMessage =
                    $"{resolution.DisplayName} tool not found for {platformName} at: {resolution.Path}. " +
                    $"Native {platformName} tool is not installed under ExternalTools/{subdirectory}/.";
            }

            return resolution;
        }

        if (platform != MBPlatform.Windows && !MBFileSystemUtil.IsExecutable(resolution.Path))
        {
            resolution.Status = MBToolStatus.NotExecutable;
            resolution.ErrorMessage =
                $"{resolution.DisplayName} tool is not executable: {resolution.Path}. " +
                "Set the executable bit (chmod +x).";
            return resolution;
        }

        resolution.Status = MBToolStatus.Available;
        resolution.ErrorMessage = null;
        return resolution;
    }

    public static List<MBToolResolution> ResolveAll(MBPlatform? platformOverride = null, string toolsRootOverride = null)
    {
        var results = new List<MBToolResolution>();
        foreach (MBTool tool in AllTools)
            results.Add(Resolve(tool, platformOverride, toolsRootOverride));
        return results;
    }
}

using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;

/// <summary>
/// Cross-platform file-system helpers for Linux compatibility:
/// case-insensitive lookups/patterns for external M&B data, Unix-safe file attribute handling,
/// and executable-bit checks.
/// </summary>
public static class MBFileSystemUtil
{
    public static string NormalizeSlashes(string path)
    {
        return string.IsNullOrEmpty(path) ? path : path.Replace('\\', '/');
    }

    public static bool FileExistsCaseInsensitive(string directory, string fileName)
    {
        return FindFileInDirectory(directory, fileName) != null;
    }

    public static string FindFileInDirectory(string directory, string fileName)
    {
        if (string.IsNullOrEmpty(directory) || string.IsNullOrEmpty(fileName) || !Directory.Exists(directory))
            return null;

        string exact = Path.Combine(directory, fileName);
        if (File.Exists(exact))
            return exact;

        try
        {
            foreach (string file in Directory.EnumerateFiles(directory))
            {
                if (string.Equals(Path.GetFileName(file), fileName, StringComparison.OrdinalIgnoreCase))
                    return file;
            }
        }
        catch (UnauthorizedAccessException) { }
        catch (IOException) { }

        return null;
    }

    public static bool DirectoryExistsCaseInsensitive(string parentDirectory, string directoryName)
    {
        return ResolveDirectoryCaseInsensitive(parentDirectory, directoryName) != null;
    }

    public static string ResolveDirectoryCaseInsensitive(string parentDirectory, string directoryName)
    {
        if (string.IsNullOrEmpty(parentDirectory) || string.IsNullOrEmpty(directoryName) || !Directory.Exists(parentDirectory))
            return null;

        string exact = Path.Combine(parentDirectory, directoryName);
        if (Directory.Exists(exact))
            return exact;

        try
        {
            foreach (string directory in Directory.EnumerateDirectories(parentDirectory))
            {
                if (string.Equals(Path.GetFileName(directory), directoryName, StringComparison.OrdinalIgnoreCase))
                    return directory;
            }
        }
        catch (UnauthorizedAccessException) { }
        catch (IOException) { }

        return null;
    }

    public static string[] GetFilesCaseInsensitive(string directory, string searchPattern, SearchOption searchOption = SearchOption.TopDirectoryOnly)
    {
        if (string.IsNullOrEmpty(directory) || string.IsNullOrEmpty(searchPattern) || !Directory.Exists(directory))
            return Array.Empty<string>();

        var results = new List<string>();
        CollectFiles(directory, searchPattern, searchOption == SearchOption.AllDirectories, results);
        return results.ToArray();
    }

    private static void CollectFiles(string directory, string pattern, bool recursive, List<string> results)
    {
        try
        {
            foreach (string file in Directory.EnumerateFiles(directory))
            {
                if (WildcardMatch(Path.GetFileName(file), pattern))
                    results.Add(file);
            }

            if (!recursive)
                return;

            foreach (string child in Directory.EnumerateDirectories(directory))
                CollectFiles(child, pattern, true, results);
        }
        catch (UnauthorizedAccessException) { }
        catch (IOException) { }
    }

    public static string[] GetDirectoriesCaseInsensitive(string rootDirectory, string directoryName, SearchOption searchOption = SearchOption.TopDirectoryOnly)
    {
        if (string.IsNullOrEmpty(rootDirectory) || string.IsNullOrEmpty(directoryName) || !Directory.Exists(rootDirectory))
            return Array.Empty<string>();

        var results = new List<string>();
        CollectDirectories(rootDirectory, directoryName, searchOption == SearchOption.AllDirectories, results);
        return results.ToArray();
    }

    private static void CollectDirectories(string directory, string directoryName, bool recursive, List<string> results)
    {
        try
        {
            foreach (string child in Directory.EnumerateDirectories(directory))
            {
                string childName = Path.GetFileName(child);
                if (string.Equals(childName, directoryName, StringComparison.OrdinalIgnoreCase))
                    results.Add(child);

                if (recursive)
                    CollectDirectories(child, directoryName, true, results);
            }
        }
        catch (UnauthorizedAccessException) { }
        catch (IOException) { }
    }

    /// <summary>
    /// Case-insensitive wildcard match supporting '*' and '?'.
    /// </summary>
    public static bool WildcardMatch(string name, string pattern)
    {
        if (name == null || pattern == null)
            return false;

        return WildcardMatchCore(name, 0, pattern, 0);
    }

    private static bool WildcardMatchCore(string name, int nameIndex, string pattern, int patternIndex)
    {
        while (patternIndex < pattern.Length)
        {
            char patternChar = pattern[patternIndex];

            if (patternChar == '*')
            {
                while (patternIndex < pattern.Length && pattern[patternIndex] == '*')
                    patternIndex++;

                if (patternIndex == pattern.Length)
                    return true;

                for (int i = nameIndex; i <= name.Length; i++)
                {
                    if (WildcardMatchCore(name, i, pattern, patternIndex))
                        return true;
                }

                return false;
            }

            if (nameIndex >= name.Length)
                return false;

            if (patternChar != '?' &&
                char.ToLowerInvariant(patternChar) != char.ToLowerInvariant(name[nameIndex]))
                return false;

            patternIndex++;
            nameIndex++;
        }

        return nameIndex == name.Length;
    }

    /// <summary>
    /// Best-effort clearing of the ReadOnly attribute. Never throws (some Unix
    /// configurations do not support all FileAttributes values).
    /// </summary>
    public static bool ClearReadOnlyAttribute(string path)
    {
        try
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
                return false;

            FileAttributes attributes = File.GetAttributes(path);
            if ((attributes & FileAttributes.ReadOnly) == FileAttributes.ReadOnly)
                File.SetAttributes(path, attributes & ~FileAttributes.ReadOnly);

            return true;
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>
    /// Deletes a file, clearing read-only attributes first when possible.
    /// Never throws.
    /// </summary>
    public static bool TryDeleteFile(string path, out string error)
    {
        error = null;

        if (string.IsNullOrEmpty(path))
        {
            error = "File path is empty.";
            return false;
        }

        try
        {
            if (!File.Exists(path))
                return true;

            ClearReadOnlyAttribute(path);
            File.Delete(path);
            return true;
        }
        catch (Exception ex)
        {
            error = ex.Message;
            return false;
        }
    }

    /// <summary>
    /// True when the file exists and can be executed by the current user.
    /// On Windows any existing file is treated as executable; on Unix this checks the +x bit via access(2).
    /// </summary>
    public static bool IsExecutable(string path)
    {
        if (string.IsNullOrEmpty(path) || !File.Exists(path))
            return false;

#if UNITY_EDITOR_WIN || UNITY_STANDALONE_WIN
        return true;
#else
#if UNITY_EDITOR_LINUX || UNITY_EDITOR_OSX
        try
        {
            return access(path, X_OK) == 0;
        }
        catch (Exception)
        {
            return false;
        }
#else
        return true;
#endif
#endif
    }

#if (UNITY_EDITOR_LINUX || UNITY_EDITOR_OSX) && !UNITY_EDITOR_WIN
    private const int X_OK = 1;

    [DllImport("libc", SetLastError = true)]
    private static extern int access(string pathname, int mode);
#endif
}

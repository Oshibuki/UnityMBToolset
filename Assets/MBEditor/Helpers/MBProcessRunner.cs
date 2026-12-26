using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;

/// <summary>
/// Result of running an external process through MBProcessRunner.
/// </summary>
public sealed class MBProcessResult
{
    public bool Started { get; set; }
    public bool TimedOut { get; set; }
    public int ExitCode { get; set; } = -1;
    public int ProcessId { get; set; }
    public string FileName { get; set; } = "";
    public IReadOnlyList<string> Arguments { get; set; } = Array.Empty<string>();
    public string StandardOutput { get; set; } = "";
    public string StandardError { get; set; } = "";
    public string ErrorMessage { get; set; } = "";

    public bool Success => Started && !TimedOut && ExitCode == 0;

    public string CommandLineForDisplay
    {
        get
        {
            var builder = new StringBuilder();
            builder.Append(QuoteArgument(FileName ?? ""));
            if (Arguments != null)
            {
                foreach (string argument in Arguments)
                {
                    builder.Append(' ');
                    builder.Append(QuoteArgument(argument ?? ""));
                }
            }

            return builder.ToString();
        }
    }

    private static string QuoteArgument(string argument)
    {
        if (string.IsNullOrEmpty(argument))
            return "\"\"";
        if (argument.IndexOfAny(new[] { ' ', '\t', '"' }) < 0)
            return argument;
        return "\"" + argument.Replace("\"", "\\\"") + "\"";
    }
}

/// <summary>
/// Unified external process runner: ArgumentList (no string quoting), async stdout/stderr,
/// timeout + kill, UTF-8 output on Unix and readable diagnostics. No cmd.exe fallback.
/// </summary>
public static class MBProcessRunner
{
    public const int DefaultTimeoutMs = 300000;

    public static MBProcessResult Run(MBTool tool, IEnumerable<string> arguments, string workingDirectory = null,
        int timeoutMs = DefaultTimeoutMs, MBPlatform? platformOverride = null, string toolsRootOverride = null)
    {
        var argumentList = new List<string>();
        if (arguments != null)
            argumentList.AddRange(arguments);

        MBToolResolution resolution = MBToolResolver.Resolve(tool, platformOverride, toolsRootOverride);
        if (!resolution.IsAvailable)
        {
            return new MBProcessResult
            {
                Started = false,
                FileName = resolution.Path,
                Arguments = argumentList,
                ErrorMessage = resolution.ErrorMessage ?? $"{resolution.DisplayName} tool is not available: {resolution.Path}"
            };
        }

        return RunPath(resolution.Path, argumentList, workingDirectory, timeoutMs);
    }

    public static MBProcessResult RunPath(string fileName, IEnumerable<string> arguments, string workingDirectory = null,
        int timeoutMs = DefaultTimeoutMs)
    {
        var argumentList = new List<string>();
        if (arguments != null)
            argumentList.AddRange(arguments);

        var result = new MBProcessResult
        {
            FileName = fileName ?? "",
            Arguments = argumentList
        };

        if (string.IsNullOrEmpty(fileName))
        {
            result.ErrorMessage = "Process file name is empty.";
            return result;
        }

        if (!File.Exists(fileName))
        {
            result.ErrorMessage = $"Tool not found at path: {fileName}";
            return result;
        }

        if (!MBFileSystemUtil.IsExecutable(fileName))
        {
            result.ErrorMessage = $"Tool is not executable (set the executable bit, e.g. chmod +x): {fileName}";
            return result;
        }

        var startInfo = new ProcessStartInfo
        {
            FileName = fileName,
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true
        };

        if (!string.IsNullOrEmpty(workingDirectory))
        {
            if (!Directory.Exists(workingDirectory))
            {
                result.ErrorMessage = $"Working directory not found: {workingDirectory}";
                return result;
            }

            startInfo.WorkingDirectory = workingDirectory;
        }

        foreach (string argument in argumentList)
            startInfo.ArgumentList.Add(argument);

#if !UNITY_EDITOR_WIN
        startInfo.StandardOutputEncoding = Encoding.UTF8;
        startInfo.StandardErrorEncoding = Encoding.UTF8;
#endif

        var stdout = new StringBuilder();
        var stderr = new StringBuilder();
        var outputGate = new object();

        using (var process = new Process { StartInfo = startInfo })
        {
            process.OutputDataReceived += (sender, args) =>
            {
                if (args.Data != null)
                {
                    lock (outputGate)
                        stdout.AppendLine(args.Data);
                }
            };
            process.ErrorDataReceived += (sender, args) =>
            {
                if (args.Data != null)
                {
                    lock (outputGate)
                        stderr.AppendLine(args.Data);
                }
            };

            try
            {
                if (!process.Start())
                {
                    result.ErrorMessage = $"Failed to start process: {fileName}";
                    return result;
                }

                result.Started = true;
                try { result.ProcessId = process.Id; } catch (Exception) { }

                process.BeginOutputReadLine();
                process.BeginErrorReadLine();

                bool exited;
                if (timeoutMs <= 0)
                {
                    process.WaitForExit();
                    exited = true;
                }
                else
                {
                    exited = process.WaitForExit(timeoutMs);
                }

                if (!exited)
                {
                    result.TimedOut = true;
                    bool killed = false;
                    try
                    {
                        if (!process.HasExited)
                        {
                            process.Kill();
                            killed = process.WaitForExit(5000);
                        }
                    }
                    catch (Exception ex)
                    {
                        result.ErrorMessage = $"Process timed out after {timeoutMs} ms and could not be killed: {ex.Message}";
                    }

                    lock (outputGate)
                    {
                        result.StandardOutput = stdout.ToString();
                        result.StandardError = stderr.ToString();
                    }

                    if (string.IsNullOrEmpty(result.ErrorMessage))
                    {
                        result.ErrorMessage = killed
                            ? $"Process timed out after {timeoutMs} ms and was terminated: {fileName}"
                            : $"Process timed out after {timeoutMs} ms: {fileName}";
                    }

                    return result;
                }

                // For WaitForExit(int), an extra parameterless wait flushes async output readers.
                process.WaitForExit();
                result.ExitCode = process.ExitCode;
            }
            catch (Exception ex)
            {
                result.ErrorMessage = $"Failed to run process '{fileName}': {ex.Message}";
                lock (outputGate)
                {
                    result.StandardOutput = stdout.ToString();
                    result.StandardError = stderr.ToString();
                }
                return result;
            }

            lock (outputGate)
            {
                result.StandardOutput = stdout.ToString();
                result.StandardError = stderr.ToString();
            }
        }

        if (result.ExitCode != 0)
            result.ErrorMessage = FormatFailure(result);

        return result;
    }

    private static string FormatFailure(MBProcessResult result)
    {
        var builder = new StringBuilder();
        builder.Append($"Process exited with code {result.ExitCode}: {result.CommandLineForDisplay}");

        if (!string.IsNullOrWhiteSpace(result.StandardError))
            builder.Append("\nSTDERR: ").Append(Truncate(result.StandardError.Trim(), 2000));

        if (!string.IsNullOrWhiteSpace(result.StandardOutput))
            builder.Append("\nSTDOUT: ").Append(Truncate(result.StandardOutput.Trim(), 2000));

        return builder.ToString();
    }

    private static string Truncate(string value, int maxLength)
    {
        if (string.IsNullOrEmpty(value) || value.Length <= maxLength)
            return value;
        return value.Substring(0, maxLength) + "...";
    }
}

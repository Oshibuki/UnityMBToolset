using System;
using System.IO;
using System.Threading;
using NUnit.Framework;

public class MBProcessRunnerTests
{
#if UNITY_EDITOR_LINUX
    [Test]
    public void Run_Echo_PreservesArgumentsWithSpacesAndChinese()
    {
        MBProcessResult result = MBProcessRunner.RunPath(
            "/bin/echo", new[] { "hello world", "中文 路径", "/tmp/a b/c.brf" });

        Assert.IsTrue(result.Success, result.ErrorMessage);
        Assert.IsTrue(result.Started);
        Assert.AreEqual(0, result.ExitCode);
        StringAssert.Contains("hello world 中文 路径 /tmp/a b/c.brf", result.StandardOutput.Trim());
    }

    [Test]
    public void Run_False_ReturnsFailureWithDiagnostic()
    {
        MBProcessResult result = MBProcessRunner.RunPath("/bin/false", new string[0]);

        Assert.IsFalse(result.Success);
        Assert.IsTrue(result.Started);
        Assert.AreNotEqual(0, result.ExitCode);
        StringAssert.Contains("exited with code", result.ErrorMessage);
    }

    [Test]
    public void Run_CapturesStderrAndExitCode()
    {
        MBProcessResult result = MBProcessRunner.RunPath(
            "/bin/sh", new[] { "-c", "printf 'bad-news\\n' >&2; exit 3" });

        Assert.IsFalse(result.Success);
        Assert.AreEqual(3, result.ExitCode);
        StringAssert.Contains("bad-news", result.StandardError);
        StringAssert.Contains("bad-news", result.ErrorMessage);
    }

    [Test]
    public void Run_Timeout_KillsProcessAndLeavesNoZombie()
    {
        MBProcessResult result = MBProcessRunner.RunPath("/bin/sleep", new[] { "30" }, null, 250);

        Assert.IsTrue(result.TimedOut);
        Assert.IsFalse(result.Success);
        StringAssert.Contains("timed out", result.ErrorMessage);
        Assert.Greater(result.ProcessId, 0);

        Thread.Sleep(150);
        MBProcessResult check = MBProcessRunner.RunPath(
            "/bin/kill", new[] { "-0", result.ProcessId.ToString() });
        Assert.IsFalse(check.Success, "Timed-out process should no longer exist after kill/wait.");
    }

    [Test]
    public void Run_WorkingDirectory_IsApplied()
    {
        using var temp = new MBTestTempDir();
        MBProcessResult result = MBProcessRunner.RunPath("/bin/pwd", new string[0], temp.Root);

        Assert.IsTrue(result.Success, result.ErrorMessage);
        Assert.AreEqual(Path.GetFullPath(temp.Root), result.StandardOutput.Trim());
    }

    [Test]
    public void Run_WithChineseDirectoryAndScriptPath_PreservesArguments()
    {
        using var temp = new MBTestTempDir();
        string directory = Path.Combine(temp.Root, "中文 目录");
        Directory.CreateDirectory(directory);
        string script = Path.Combine(directory, "echo script.sh");
        File.WriteAllText(script, "#!/bin/sh\nprintf '%s\\n' \"$1\"\n");

        MBProcessResult chmod = MBProcessRunner.RunPath("/bin/chmod", new[] { "+x", script });
        Assert.IsTrue(chmod.Success, chmod.ErrorMessage);

        MBProcessResult result = MBProcessRunner.RunPath(script, new[] { "参数 with space" }, directory);
        Assert.IsTrue(result.Success, result.ErrorMessage);
        Assert.AreEqual("参数 with space", result.StandardOutput.Trim());
    }

    [Test]
    public void Run_MissingTool_ReturnsReadableErrorWithoutThrowing()
    {
        using var temp = new MBTestTempDir();
        MBProcessResult result = MBProcessRunner.Run(
            MBTool.TerrainGenerator, new[] { "arg" }, null, 1000, MBPlatform.Linux, temp.Root);

        Assert.IsFalse(result.Started);
        Assert.IsFalse(result.Success);
        StringAssert.Contains("not found", result.ErrorMessage);
    }

    [Test]
    public void Run_NotExecutableTool_ReturnsReadableErrorThenSucceedsAfterChmod()
    {
        using var temp = new MBTestTempDir();
        string linuxDirectory = Path.Combine(temp.Root, "linux");
        Directory.CreateDirectory(linuxDirectory);
        string toolPath = Path.Combine(linuxDirectory, "brf_sync");
        File.WriteAllText(toolPath, "#!/bin/sh\nexit 0\n");

        MBProcessResult notExecutable = MBProcessRunner.Run(
            MBTool.BrfSync, new[] { "info" }, null, 1000, MBPlatform.Linux, temp.Root);
        Assert.IsFalse(notExecutable.Started);
        Assert.IsFalse(notExecutable.Success);
        StringAssert.Contains("not executable", notExecutable.ErrorMessage);

        MBProcessResult chmod = MBProcessRunner.RunPath("/bin/chmod", new[] { "+x", toolPath });
        Assert.IsTrue(chmod.Success, chmod.ErrorMessage);

        MBProcessResult success = MBProcessRunner.Run(
            MBTool.BrfSync, new[] { "info" }, null, 5000, MBPlatform.Linux, temp.Root);
        Assert.IsTrue(success.Success, success.ErrorMessage);
    }

    [Test]
    public void RunPath_NonExecutableFile_ReturnsReadableError()
    {
        using var temp = new MBTestTempDir();
        string file = Path.Combine(temp.Root, "plain.sh");
        File.WriteAllText(file, "#!/bin/sh\nexit 0\n");

        MBProcessResult result = MBProcessRunner.RunPath(file, new string[0]);
        Assert.IsFalse(result.Started);
        StringAssert.Contains("not executable", result.ErrorMessage);
    }
#endif
}

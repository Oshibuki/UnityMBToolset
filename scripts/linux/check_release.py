#!/usr/bin/env python3
"""UMB-L20/L21/L22 release checks for the Linux port.

Verifies dead Windows assets are removed, active Windows tools remain, Linux tools are
present/executable, no production C# directly references .exe outside the platform
adaptation layer, and the release docs/scripts/CI configuration exist.
"""
import importlib.util
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
errors = []
passes = []


def ok(message):
    passes.append(message)
    print("[release] OK: " + message)


def fail(message):
    errors.append(message)
    print("[release] FAIL: " + message, file=sys.stderr)


def rel(path):
    return os.path.join(ROOT, path)


# 1) Dead Windows assets / dead code removed by UMB-L20.
DEAD_PATHS = [
    "Assets/MBEditor/ExternalTools/mb_data_to_json.exe",
    "Assets/MBEditor/ExternalTools/mb_data_to_json.exe.meta",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_unpacked_reindex.exe",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_unpacked_reindex.exe.meta",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_unpacked_raise_height.exe",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_unpacked_raise_height.exe.meta",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_mo_remap_all_with_log.ps1",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_mo_remap_all_with_log.ps1.meta",
    "Assets/MBEditor/Tools/BRFProcces/BRFProcessHandler.cs",
    "Assets/MBEditor/Tools/BRFProcces/BRFProcessHandler.cs.meta",
]
for path in DEAD_PATHS:
    if os.path.exists(rel(path)):
        fail("dead Windows asset/code still present: " + path)
if not errors:
    ok("dead Windows assets and BRFProcessHandler.cs removed")

# 2) Legacy symbols removed from C# sources.
LEGACY_SYMBOLS = ["MBDataJsonConverterPath", "MBDataJsonConverter", "BRFProcessHandler"]
legacy_hits = []
for base, _dirs, files in os.walk(rel("Assets")):
    for name in files:
        if not name.endswith(".cs"):
            continue
        full = os.path.join(base, name)
        with open(full, encoding="utf-8", errors="replace") as handle:
            for lineno, line in enumerate(handle, 1):
                for symbol in LEGACY_SYMBOLS:
                    if symbol in line:
                        legacy_hits.append("%s:%d: %s" % (os.path.relpath(full, ROOT), lineno, line.strip()))
if legacy_hits:
    fail("legacy removed symbol still referenced:\n  " + "\n  ".join(legacy_hits))
else:
    ok("legacy MBDataJsonConverter / BRFProcessHandler symbols removed")

# 3) Active Windows tools preserved (Windows behavior unchanged).
ACTIVE_WINDOWS_TOOLS = [
    "Assets/MBEditor/ExternalTools/texconv.exe",
    "Assets/MBEditor/ExternalTools/Converters/ms_converter.exe",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_unpack.exe",
    "Assets/MBEditor/ExternalTools/MabScoTools/mab_sco_repack.exe",
    "Assets/MBEditor/ExternalTools/TerrainGenerator/TerrainGenerator.exe",
    "Assets/MBEditor/ExternalTools/BrfSync/brf_sync.exe",
]
for path in ACTIVE_WINDOWS_TOOLS:
    if not os.path.isfile(rel(path)):
        fail("active Windows tool missing: " + path)
if all(os.path.isfile(rel(path)) for path in ACTIVE_WINDOWS_TOOLS):
    ok("all 6 active Windows .exe tools preserved")

# 3b) Runtime dependency next to the Windows SCO PyInstaller executables.
# Iteration 5 wrongly deleted python38.dll; the original mab_sco_*.exe exit with
# code 53 (no output) when the DLL is missing, verified with Wine on real SCO files.
SCO_RUNTIME_DEPS = [
    "Assets/MBEditor/ExternalTools/MabScoTools/python38.dll",
    "Assets/MBEditor/ExternalTools/MabScoTools/python38.dll.meta",
]
for path in SCO_RUNTIME_DEPS:
    full = rel(path)
    if not os.path.isfile(full) or os.path.getsize(full) == 0:
        fail("Windows SCO runtime dependency missing or empty: " + path)
if all(os.path.isfile(rel(path)) and os.path.getsize(rel(path)) > 0 for path in SCO_RUNTIME_DEPS):
    ok("Windows SCO runtime dependency python38.dll preserved")

# 4) Linux native tools present and executable.
LINUX_TOOLS = ["texconv", "brf_sync", "ms_converter", "mab_sco_unpack", "mab_sco_repack", "TerrainGenerator"]
for tool in LINUX_TOOLS:
    path = "Assets/MBEditor/ExternalTools/linux/" + tool
    full = rel(path)
    if not os.path.isfile(full):
        fail("missing Linux tool: " + path)
    elif not os.access(full, os.X_OK):
        fail("Linux tool is not executable: " + path)
if all(os.path.isfile(rel("Assets/MBEditor/ExternalTools/linux/" + t)) and
       os.access(rel("Assets/MBEditor/ExternalTools/linux/" + t), os.X_OK) for t in LINUX_TOOLS):
    ok("all 6 Linux native tools present and executable")

# 5) No direct .exe references in business C# outside the platform adaptation layer.
ALLOWED_EXE_FILES = {
    "Assets/MBEditor/Helpers/MBToolResolver.cs",
    "Assets/MBEditor/Helpers/MBPlatformIntegration.cs",
    "Assets/MBEditor/Core/Settings/MBEditorSettings.cs",
    "Assets/MBEditor/Core/Settings/MBEditorSettingsWindow.cs",
}
exe_hits = []
for base, _dirs, files in os.walk(rel("Assets/MBEditor")):
    for name in files:
        if not name.endswith(".cs"):
            continue
        full = os.path.join(base, name)
        rel_path = os.path.relpath(full, ROOT)
        if rel_path.startswith("Assets/MBEditor/Tests/") or rel_path in ALLOWED_EXE_FILES:
            continue
        with open(full, encoding="utf-8", errors="replace") as handle:
            for lineno, line in enumerate(handle, 1):
                stripped = line.strip()
                if stripped.startswith("//") or stripped.startswith("*"):
                    continue
                if ".exe" in stripped:
                    exe_hits.append("%s:%d: %s" % (rel_path, lineno, stripped))
if exe_hits:
    fail("direct .exe reference in business C# outside platform adapter:\n  " + "\n  ".join(exe_hits))
else:
    ok("no direct .exe references in business C# (platform adapters/tests excluded)")

# 6) Release documentation, scripts and CI configuration.
REQUIRED_FILES = [
    "README.md",
    "RepoDoc/InstallationGuide.md",
    "scripts/linux/setup-tools.sh",
    "scripts/linux/verify.sh",
    "scripts/linux/verify_gpu.sh",
    "scripts/linux/smoke_tools.sh",
    "scripts/linux/check_release.py",
    ".github/workflows/linux-verify.yml",
    "docs/linux/desktop-gui-acceptance.md",
    "docs/linux/gpu-shader-verification.md",
    "docs/linux/windows-regression-checklist.md",
    "docs/linux/ci.md",
    "docs/linux/iteration-5-verification.md",
    "Assets/MBEditor/ExternalTools/linux/PROVENANCE.md",
    "Assets/MBEditor/ExternalTools/linux/ms_converters/_py2compat.py",
    "tests/linux/fixtures/module_e2e/module.ini",
]
for path in REQUIRED_FILES:
    if not os.path.isfile(rel(path)):
        fail("required release file missing: " + path)
if all(os.path.isfile(rel(path)) for path in REQUIRED_FILES):
    ok("release docs, scripts, CI workflow and E2E fixture present")

for script in ["scripts/linux/setup-tools.sh", "scripts/linux/verify.sh", "scripts/linux/verify_gpu.sh", "scripts/linux/smoke_tools.sh"]:
    if os.path.isfile(rel(script)) and not os.access(rel(script), os.X_OK):
        fail("script is not executable: " + script)
    elif os.path.isfile(rel(script)):
        ok("script executable: " + script)

with open(rel("README.md"), encoding="utf-8", errors="replace") as handle:
    readme = handle.read()
if "Linux" not in readme:
    fail("README.md does not document Linux support")
if "mb_warband_linux" not in readme:
    fail("README.md does not mention native Linux Warband path (mb_warband_linux)")

with open(rel("RepoDoc/InstallationGuide.md"), encoding="utf-8", errors="replace") as handle:
    guide = handle.read()
if "Linux" not in guide or "setup-tools.sh" not in guide:
    fail("RepoDoc/InstallationGuide.md is missing Linux installation/setup-tools instructions")

with open(rel(".github/workflows/linux-verify.yml"), encoding="utf-8", errors="replace") as handle:
    workflow = handle.read()
if "verify.sh" not in workflow or "setup-tools.sh" not in workflow:
    fail("CI workflow does not run setup-tools.sh and verify.sh")

with open(rel("scripts/linux/verify.sh"), encoding="utf-8", errors="replace") as handle:
    verify = handle.read()
if "check_release.py" not in verify:
    fail("scripts/linux/verify.sh does not run check_release.py")

# 7) Python 2 compatibility layer must not depend on lib2to3 (removed in Python 3.13).
# The ms_converter tool is a Python 3 script, so CI hosted runners (Python 3.14) and
# user machines on 3.13+ must still translate legacy Module System sources.
PY2COMPAT = "Assets/MBEditor/ExternalTools/linux/ms_converters/_py2compat.py"
with open(rel(PY2COMPAT), encoding="utf-8", errors="replace") as handle:
    py2compat_source = handle.read()
_py2compat_imports = [line.strip() for line in py2compat_source.splitlines()
                        if re.match(r"^\s*(from\s+lib2to3\b|import\s+lib2to3\b)", line)]
if _py2compat_imports:
    fail("_py2compat.py must not import lib2to3 (removed in Python 3.13): " + "; ".join(_py2compat_imports))
else:
    ok("_py2compat.py has no lib2to3 dependency (Python 3.13+ compatible)")

# 8) Functional probe: translate a legacy Python 2 print source with the shipped helper.
# Keep the Assets/ tree clean: do not write __pycache__ next to the helper.
_dont_write_bytecode_was = sys.dont_write_bytecode
sys.dont_write_bytecode = True
_py2compat_spec = importlib.util.spec_from_file_location("_umb_py2compat_probe", rel(PY2COMPAT))
_py2compat_probe = importlib.util.module_from_spec(_py2compat_spec)
try:
    _py2compat_spec.loader.exec_module(_py2compat_probe)
    _probe_src = 'x = 1\nprint "legacy", x,\nif x:\n    print >>sys.stderr, "warn"\n'
    _translated = _py2compat_probe.translate_py2_source(_probe_src, "<probe>")
    compile(_translated, "<probe>", "exec")
    if 'print("legacy", x, end=" ")' not in _translated or 'print("warn", file=sys.stderr)' not in _translated:
        fail("_py2compat.py print translation produced unexpected output: %r" % _translated)
    else:
        ok("_py2compat.py translates Python 2 print statements (probe compiles)")
except Exception as _probe_error:
    fail("_py2compat.py functional probe failed: %s: %s" % (type(_probe_error).__name__, _probe_error))
finally:
    sys.dont_write_bytecode = _dont_write_bytecode_was

if errors:
    print("[release] FAILED: %d issue(s)" % len(errors), file=sys.stderr)
    sys.exit(1)

print("[release] PASS: %d checks passed" % len(passes))
sys.exit(0)

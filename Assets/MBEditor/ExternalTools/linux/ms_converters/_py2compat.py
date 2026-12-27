# -*- coding: utf-8 -*-
"""Python 2 compatibility layer for legacy Mount & Blade Module System sources.

The official TaleWorlds Module System (1.171) ships Python 2 source files
(print statements, xrange, long, ...). The Linux ms_converter is a Python 3
port, so it must still be able to load those sources without modifying the
user's Module System directory. This module translates Python 2 syntax in
memory (print statements) and provides the small set of Python 2 builtins used
by real module data files. Source files on disk are never rewritten.
"""

import ast
import builtins
import functools
import importlib.abc
import importlib.util
import io
import logging
import os
import sys
import tokenize
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", message=".*lib2to3.*")

_TRANSLATOR = None


def _get_translator():
    global _TRANSLATOR
    if _TRANSLATOR is None:
        logging.getLogger("lib2to3").setLevel(logging.ERROR)
        from lib2to3 import refactor
        _TRANSLATOR = refactor.RefactoringTool(["lib2to3.fixes.fix_print"])
    return _TRANSLATOR


def _decode_source(raw, filename):
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    except (SyntaxError, UnicodeDecodeError):
        encoding = "utf-8"
    try:
        return raw.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return raw.decode("latin-1")


def translate_py2_source(text, filename):
    return str(_get_translator().refactor_string(text, filename or "<string>"))


def compile_source(raw, filename):
    """Compile source bytes, translating Python 2 print syntax when required."""
    text = _decode_source(raw, filename)
    try:
        ast.parse(text, filename)
    except SyntaxError as py3_error:
        try:
            translated = translate_py2_source(text, filename)
            return compile(translated, filename, "exec", dont_inherit=True), True
        except TabError:
            translated = translate_py2_source(text.expandtabs(8), filename)
            return compile(translated, filename, "exec", dont_inherit=True), True
        except SyntaxError:
            raise py3_error
    return compile(text, filename, "exec", dont_inherit=True), False


def py2_cmp(a, b):
    return (a > b) - (a < b)


def _py2_execfile(filename, globals_dict=None, locals_dict=None):
    with io.open(filename, "rb") as handle:
        raw = handle.read()
    code, _ = compile_source(raw, filename)
    if globals_dict is None:
        globals_dict = {"__name__": "__main__", "__file__": filename}
    if locals_dict is None:
        locals_dict = globals_dict
    if "__builtins__" not in globals_dict:
        globals_dict["__builtins__"] = py2_builtins()
    exec(code, globals_dict, locals_dict)


def py2_builtins():
    """Return a builtins dict including the Python 2 names used by module data."""
    b = dict(builtins.__dict__)
    b.update({
        "xrange": range,
        "long": int,
        "unicode": str,
        "basestring": str,
        "raw_input": input,
        "unichr": chr,
        "reduce": functools.reduce,
        "cmp": py2_cmp,
        "execfile": _py2_execfile,
        "file": b.get("open", open),
    })
    return b


def _read_source(path):
    with io.open(path, "rb") as handle:
        return handle.read()


class Py2SourceLoader(importlib.abc.Loader):
    def __init__(self, path):
        self.path = path

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        raw = _read_source(self.path)
        code, _ = compile_source(raw, self.path)
        module.__dict__["__builtins__"] = py2_builtins()
        exec(code, module.__dict__)


def load_module_from_path(module_name, path):
    loader = Py2SourceLoader(path)
    spec = importlib.util.spec_from_file_location(module_name, path, loader=loader)
    if spec is None or spec.loader is None:
        raise ImportError("Cannot load module %s from %s" % (module_name, path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


def exec_source_file(path, namespace=None):
    if namespace is None:
        namespace = {}
    raw = _read_source(path)
    code, _ = compile_source(raw, path)
    namespace.setdefault("__name__", "__module_system_source__")
    namespace.setdefault("__file__", path)
    namespace["__builtins__"] = py2_builtins()
    exec(code, namespace)
    return namespace


class SourceDirFinder(importlib.abc.MetaPathFinder):
    """Import hook that applies Python 2 compatibility to modules in source_dir."""

    def __init__(self, source_dir):
        self.source_dir = os.path.abspath(source_dir)
        self._index = None

    def _build_index(self):
        index = {}
        try:
            for name in os.listdir(self.source_dir):
                full = os.path.join(self.source_dir, name)
                if os.path.isfile(full) and name.endswith(".py"):
                    stem = name[:-3]
                    index.setdefault(stem, full)
                    index.setdefault(stem.lower(), full)
        except OSError:
            pass
        self._index = index

    def find_spec(self, fullname, path=None, target=None):
        if "." in fullname:
            return None
        if self._index is None:
            self._build_index()
        file_path = self._index.get(fullname)
        if file_path is None:
            file_path = self._index.get(fullname.lower())
        if file_path is None:
            return None
        return importlib.util.spec_from_file_location(
            fullname, file_path, loader=Py2SourceLoader(file_path))


def install_source_dir_hook(source_dir):
    finder = SourceDirFinder(source_dir)
    sys.meta_path.insert(0, finder)
    return finder


def remove_source_dir_hook(finder):
    if finder is not None:
        try:
            sys.meta_path.remove(finder)
        except ValueError:
            pass

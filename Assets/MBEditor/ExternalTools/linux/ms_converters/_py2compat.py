# -*- coding: utf-8 -*-
"""Python 2 compatibility layer for legacy Mount & Blade Module System sources.

The official TaleWorlds Module System (1.171) ships Python 2 source files
(print statements, xrange, long, ...). The Linux ms_converter is a Python 3
port, so it must still be able to load those sources without modifying the
user's Module System directory. This module translates Python 2 syntax in
memory (print statements) and provides the small set of Python 2 builtins used
by real module data files. Source files on disk are never rewritten.

The print-statement translation is implemented with the standard library
tokenize module only: lib2to3 was removed in Python 3.13, so the converter must
keep working on Python 3.13+ (including GitHub Actions hosted runners).
"""

import ast
import builtins
import functools
import importlib.abc
import importlib.util
import io
import os
import sys
import tokenize

_OPEN_BRACKETS = {"(": ")", "[": "]", "{": "}"}
_CLOSE_BRACKETS = frozenset((")", "]", "}"))
_SKIP_TOKEN_TYPES = frozenset((tokenize.NL, tokenize.COMMENT, tokenize.ENCODING))
# Operators that make a leading "print" a name/expression instead of a statement
# (e.g. "print = 1", "print.attr"). Everything else after a statement-initial
# "print" is a Python 2 print argument list (including "print [1, 2]").
_NOT_PRINT_STATEMENT_OPS = frozenset(("=", "."))
# Keywords that may introduce an inline suite after ':' (e.g. "if x: print 1").
_SUITE_KEYWORDS = frozenset((
    "if", "elif", "else", "for", "while", "try", "except", "finally", "with",
    "def", "class",
))


def _line_offsets(text):
    offsets = [0]
    index = 0
    while True:
        newline = text.find("\n", index)
        if newline == -1:
            break
        index = newline + 1
        offsets.append(index)
    return offsets


def _offset(offsets, pos):
    row, col = pos
    return offsets[row - 1] + col


def _next_significant(tokens, index):
    while index < len(tokens):
        token_type = tokens[index].type
        if token_type in _SKIP_TOKEN_TYPES or token_type in (tokenize.INDENT, tokenize.DEDENT):
            index += 1
            continue
        return index
    return index


def _statement_tokens(tokens, start_index):
    """Collect the tokens of one Python 2 print statement argument list.

    Stops at the logical NEWLINE, a top-level ';', or a top-level comment.
    Returns (arg_tokens, end_index) where end_index is the first token that
    belongs to the next statement.
    """
    arg_tokens = []
    depth = 0
    index = start_index
    while index < len(tokens):
        tok = tokens[index]
        if tok.type == tokenize.OP:
            if tok.string in _OPEN_BRACKETS:
                depth += 1
            elif tok.string in _CLOSE_BRACKETS:
                depth = max(0, depth - 1)
            elif depth == 0 and tok.string == ";":
                break
        elif depth == 0 and tok.type in (tokenize.NEWLINE, tokenize.COMMENT, tokenize.ENDMARKER):
            break
        arg_tokens.append(tok)
        index += 1
    return arg_tokens, index


def _top_level_comma(tokens, index):
    """Return True when tokens[index] is a ',' outside any bracket."""
    depth = 0
    for tok in tokens[:index]:
        if tok.type == tokenize.OP:
            if tok.string in _OPEN_BRACKETS:
                depth += 1
            elif tok.string in _CLOSE_BRACKETS:
                depth = max(0, depth - 1)
    tok = tokens[index]
    return tok.type == tokenize.OP and tok.string == "," and depth == 0


def _parse_print_args(tokens):
    """Split print arguments into (redirect_file_tokens, arg_tokens, trailing_comma)."""
    if not tokens:
        return [], [], False
    file_tokens = []
    if tokens[0].type == tokenize.OP and tokens[0].string == ">>":
        depth = 0
        index = 1
        while index < len(tokens):
            tok = tokens[index]
            if tok.type == tokenize.OP:
                if tok.string in _OPEN_BRACKETS:
                    depth += 1
                elif tok.string in _CLOSE_BRACKETS:
                    depth = max(0, depth - 1)
                elif tok.string == "," and depth == 0:
                    break
            file_tokens.append(tok)
            index += 1
        tokens = tokens[index + 1:] if index < len(tokens) else []
        if not file_tokens:
            raise SyntaxError("print >> requires a file expression")
        if not tokens:
            return file_tokens, [], False
    trailing_comma = False
    last = len(tokens) - 1
    while last >= 0 and tokens[last].type in (tokenize.NL, tokenize.COMMENT):
        last -= 1
    if last >= 0 and _top_level_comma(tokens, last):
        trailing_comma = True
        tokens = tokens[:last]
    return file_tokens, tokens, trailing_comma


def _span_text(text, offsets, tokens):
    start = _offset(offsets, tokens[0].start)
    end = _offset(offsets, tokens[-1].end)
    return text[start:end]


def _format_print_call(text, offsets, file_tokens, arg_tokens, trailing_comma):
    parts = []
    if arg_tokens:
        parts.append(_span_text(text, offsets, arg_tokens))
    if trailing_comma:
        parts.append('end=" "')
    if file_tokens:
        parts.append("file=" + _span_text(text, offsets, file_tokens))
    return "print(" + ", ".join(parts) + ")"


def _decode_source(raw, filename):
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    except (SyntaxError, UnicodeDecodeError):
        encoding = "utf-8"
    try:
        return raw.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return raw.decode("latin-1")


def _paren_group_end(tokens, open_index):
    """Return the index of the matching ')' for tokens[open_index] '(' or -1."""
    depth = 0
    for index in range(open_index, len(tokens)):
        tok = tokens[index]
        if tok.type == tokenize.OP:
            if tok.string in _OPEN_BRACKETS:
                depth += 1
            elif tok.string in _CLOSE_BRACKETS:
                depth -= 1
                if depth == 0:
                    return index
    return -1


def translate_py2_source(text, filename):
    """Translate Python 2 print statements in memory using tokenize only.

    Mirrors the subset of lib2to3.fixes.fix_print needed by Module System
    sources: bare print, print args (with optional trailing comma -> end=\" \"),
    print >>file, args -> file=..., and print (a, b) tuples (kept as a tuple
    argument). Expressions and line endings are kept verbatim; text inside
    strings/comments is never touched.
    """
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    offsets = _line_offsets(text)
    replacements = []
    statement_start = True
    statement_keyword = None
    last_significant = None
    depth = 0
    index = 0
    while index < len(tokens):
        tok = tokens[index]
        if tok.type in _SKIP_TOKEN_TYPES:
            index += 1
            continue
        if tok.type in (tokenize.INDENT, tokenize.DEDENT, tokenize.NEWLINE):
            statement_start = True
            statement_keyword = None
            last_significant = None
            depth = 0
            index += 1
            continue
        if tok.type == tokenize.OP:
            if tok.string in _OPEN_BRACKETS:
                depth += 1
                statement_start = False
            elif tok.string in _CLOSE_BRACKETS:
                depth = max(0, depth - 1)
                statement_start = False
            elif depth == 0 and tok.string == ";":
                statement_start = True
                statement_keyword = None
            elif depth == 0 and tok.string == ":":
                statement_start = True
            else:
                statement_start = False
            last_significant = tok
            index += 1
            continue
        if tok.type == tokenize.NAME and tok.string == "print" and depth == 0 and statement_start:
            # Inside an annotation (e.g. "x: print") ':' is not a suite colon.
            if (last_significant is not None and last_significant.type == tokenize.OP
                    and last_significant.string == ":"
                    and statement_keyword not in _SUITE_KEYWORDS):
                statement_start = False
                last_significant = tok
                index += 1
                continue
            next_index = _next_significant(tokens, index + 1)
            next_tok = tokens[next_index] if next_index < len(tokens) else None
            if next_tok is None or next_tok.type in (tokenize.NEWLINE, tokenize.ENDMARKER) or (
                    next_tok.type == tokenize.OP and next_tok.string == ";"):
                start = _offset(offsets, tok.start)
                end = _offset(offsets, tok.end)
                replacements.append((start, end, "print()"))
                statement_start = False
                last_significant = tok
                index += 1
                continue
            if next_tok.type == tokenize.OP and next_tok.string == "(":
                close_index = _paren_group_end(tokens, next_index)
                arg_tokens, end_index = _statement_tokens(tokens, index + 1)
                if close_index != -1 and end_index == close_index + 1:
                    inner = [t for t in tokens[next_index + 1:close_index] if t.type not in _SKIP_TOKEN_TYPES]
                    if not inner or (len(inner) == 1 and inner[0].type in (tokenize.NAME, tokenize.STRING)):
                        # "print (x)" / "print ()" — already a valid Python 3
                        # call with identical meaning; leave it untouched.
                        statement_start = False
                        last_significant = tok
                        index += 1
                        continue
                    # "print (x + 1)" / "print (a, b)" — parenthesized expression in
                    # a Python 2 print statement; wrap like lib2to3 does.
                    call = "print((" + _span_text(text, offsets, inner) + "))"
                    last_tok = tokens[close_index]
                    replacements.append((_offset(offsets, tok.start),
                                         _offset(offsets, last_tok.end), call))
                    statement_start = False
                    last_significant = last_tok
                    index = end_index
                    continue
                # More tokens after the closing paren (e.g. 'print (a, b), c'):
                # Python 2 print statement whose first argument starts with a
                # parenthesized expression — fall through to the general case.
            if next_tok.type == tokenize.OP and next_tok.string in _NOT_PRINT_STATEMENT_OPS:
                statement_start = False
                last_significant = tok
                index += 1
                continue
            arg_tokens, end_index = _statement_tokens(tokens, index + 1)
            file_tokens, arg_tokens, trailing_comma = _parse_print_args(arg_tokens)
            call = _format_print_call(text, offsets, file_tokens, arg_tokens, trailing_comma)
            start = _offset(offsets, tok.start)
            last_tok = tokens[end_index - 1]
            end = _offset(offsets, last_tok.end)
            replacements.append((start, end, call))
            statement_start = False
            last_significant = last_tok
            index = end_index
            continue
        if statement_start and tok.type == tokenize.NAME and statement_keyword is None:
            statement_keyword = tok.string
        statement_start = False
        last_significant = tok
        index += 1
    if not replacements:
        return text
    parts = []
    last = 0
    for start, end, replacement in sorted(replacements):
        parts.append(text[last:start])
        parts.append(replacement)
        last = end
    parts.append(text[last:])
    return "".join(parts)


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

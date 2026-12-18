"""Tiny clang-format-like tidy pass (pure Python) + optional real clang-format."""
import shutil
import subprocess

WIDTH = 100
INDENT = "    "


def _split_args(s):
    """Split on top-level commas (ignores commas inside (), <>, [] and strings)."""
    out, depth, cur, quote, i = [], 0, "", None, 0
    while i < len(s):
        c = s[i]
        cur += c
        if quote:
            if c == "\\":
                i += 1
                cur += s[i] if i < len(s) else ""
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            out.append(cur[:-1].strip())
            cur = ""
        i += 1
    out.append(cur.strip())
    return out


def _match(text, start):
    depth, quote = 0, None
    for i in range(start, len(text)):
        c = text[i]
        if quote:
            if c == quote and text[i - 1] != "\\":
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def wrap_line(text, width=WIDTH):
    """Break an over-long call one argument per line, continuation indent +4."""
    text = text.rstrip()
    if len(text) <= width:
        return [text]
    pad = text[:len(text) - len(text.lstrip())]
    pos = text.find("(")
    while pos != -1:
        end = _match(text, pos)
        if end != -1:
            args = _split_args(text[pos + 1:end])
            if len(args) > 1:
                cont = pad + INDENT
                lines = [text[:pos + 1]]
                lines += [cont + a + "," for a in args[:-1]]
                lines.append(cont + args[-1] + text[end:])
                return [ln for part in lines for ln in wrap_line(part, width)]
        pos = text.find("(", pos + 1)
    return _split_logic(text, pad, width)


def _split_logic(text, pad, width):
    """Break a long `a && b || c` after its top-level logical operators, continuation indent +4."""
    # inside `if (...)` / `while (...)` the condition's operators sit one paren level down
    head = text.lstrip()
    base = 1 if head.startswith(("if (", "while (", "} else if (", "else if (")) else 0
    parts, depth, quote, start, i = [], 0, None, 0, 0
    while i < len(text):
        c = text[i]
        if quote:
            i += 2 if c == "\\" else 1
            quote = None if c == quote else quote
            continue
        if c in "\"'":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == base and text[i:i + 4] in (" && ", " || "):
            parts.append(text[start:i + 3])
            start = i + 4
            i += 3
        i += 1
    if not parts:
        return [text]
    parts.append(text[start:])
    return [parts[0]] + [pad + "    " + p.strip() for p in parts[1:]]


def clang_format_path():
    return shutil.which("clang-format")


def clang_format(text, brace_style="allman"):
    """Pipe C++ through clang-format; None when unavailable/failed (caller keeps built-in output)."""
    exe = clang_format_path()
    if not exe:
        return None
    braces = "Allman" if brace_style == "allman" else "Attach"
    style = f"{{BasedOnStyle: LLVM, IndentWidth: 4, ColumnLimit: 100, BreakBeforeBraces: {braces}}}"
    try:
        r = subprocess.run([exe, f"--style={style}"], input=text, capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout.strip() else None


def format_code(text, dialect=""):
    """Pure, idempotent tidy: no tabs/trailing blanks, single blank lines, long calls wrapped, one final newline."""
    out, blank = [], False
    for raw in text.expandtabs(4).splitlines():
        line = raw.rstrip()
        if not line:
            if out and not blank:
                out.append("")
            blank = True
            continue
        blank = False
        out += wrap_line(line)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"

"""Syntax highlighting (Visual Studio Dark style) + bracket-pair colouring for the code panel.

A tiny per-line scanner instead of regex rules, so strings/comments are never mistaken for code and bracket
depth can be carried from one line to the next (wrapped calls, Allman braces)."""
import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from app import theme

CPP_CONTROL = {"if", "else", "for", "while", "do", "switch", "case", "default", "break", "continue", "return",
               "goto", "try", "catch", "throw"}
CPP_KEYWORDS = {"auto", "const", "constexpr", "static", "void", "class", "struct", "enum", "new", "delete",
                "nullptr", "true", "false", "this", "sizeof", "namespace", "using", "template", "typename",
                "override", "virtual", "public", "private", "protected", "inline", "explicit", "operator",
                "typedef", "unsigned", "signed", "mutable", "volatile", "friend", "final"}
CPP_TYPES = {"int", "int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64", "bool", "float",
             "double", "char", "short", "long", "FString", "FName", "FText", "FVector", "FRotator",
             "FTransform", "FLinearColor", "FVector2D", "FIntPoint", "FHitResult", "TArray", "TMap", "TSet",
             "TSubclassOf", "TObjectPtr", "TWeakObjectPtr", "TSoftObjectPtr", "TFunction"}
CPP_MACROS = {"UFUNCTION", "UPROPERTY", "UCLASS", "USTRUCT", "UENUM", "UINTERFACE", "GENERATED_BODY",
              "UPARAM", "UMETA", "BlueprintOverride", "BlueprintCallable", "BlueprintPure", "EditAnywhere"}

VERSE_CONTROL = {"if", "else", "for", "loop", "case", "return", "break", "continue", "block", "defer", "then",
                 "do", "until", "of"}
VERSE_KEYWORDS = {"set", "var", "and", "or", "not", "true", "false", "class", "struct", "enum", "module",
                  "using", "spawn", "sync", "race", "rush", "branch", "suspends", "override", "decides",
                  "transacts", "varies", "converges", "computes", "public", "private", "protected", "final",
                  "abstract", "native", "external", "type", "where", "is", "in"}
VERSE_TYPES = {"int", "float", "logic", "string", "char", "void", "any", "comparable", "array", "map", "tuple",
               "vector3", "rotation", "transform", "message", "option", "false", "true"}

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUMBER = re.compile(r"(?:0[xX][0-9A-Fa-f]+|\d+\.?\d*(?:[eE][+-]?\d+)?[fFuUlL]*|\.\d+[fF]?)")
UE_TYPE = re.compile(r"^(?:[AUFESTI]|TE)(?:[A-Z][A-Za-z0-9]*|_[A-Za-z0-9_]+)$")  # AActor UObject FVector EFoo T...
OPEN, CLOSE = "([{", ")]}"
PAIR = {")": "(", "]": "[", "}": "{"}

# token key -> default colour (Visual Studio 2022 Dark); overridden by the theme's syntax.* tokens
DEFAULTS = {
    "syntax.keyword": "#569CD6", "syntax.control": "#D8A0DF", "syntax.type": "#4EC9B0",
    "syntax.function": "#DCDCAA", "syntax.string": "#D69D85", "syntax.number": "#B5CEA8",
    "syntax.comment": "#57A64A", "syntax.macro": "#BD63C5", "syntax.enum": "#B8D7A3",
    "syntax.bracket.0": "#FFD700", "syntax.bracket.1": "#DA70D6", "syntax.bracket.2": "#179FFF",
    "code.fg": "#D4D4D4", "code.bg": "#1E1E1E",
}


def _tok(key):
    try:
        return theme.current().get(key)
    except KeyError:
        return DEFAULTS[key]


def classify_words(dialect):
    if dialect == "verse":
        return VERSE_CONTROL, VERSE_KEYWORDS, VERSE_TYPES
    return CPP_CONTROL, CPP_KEYWORDS, CPP_TYPES


def scan_line(line, dialect, depth=0):
    """-> ([(start, length, kind)], depth_after). kind: keyword control type function string number comment
    macro enum bracket0/1/2/ (bracket colours cycle with nesting depth, like VS bracket-pair colorization)."""
    control, keywords, types = classify_words(dialect)
    comment = "#" if dialect == "verse" else "//"
    out, i, n = [], 0, len(line)
    prev_sig = ""            # last significant (non-space) text token, to spot `::member` and `<Type>`
    while i < n:
        c = line[i]
        if c.isspace():
            i += 1
            continue
        if line.startswith(comment, i):
            out.append((i, n - i, "comment"))
            break
        if c == '"':
            j = i + 1
            while j < n and line[j] != '"':
                j += 2 if line[j] == "\\" else 1
            j = min(j + 1, n)
            out.append((i, j - i, "string"))
            i, prev_sig = j, '"'
            continue
        if c in OPEN:
            out.append((i, 1, f"bracket{depth % 3}"))
            depth += 1
            i, prev_sig = i + 1, c
            continue
        if c in CLOSE:
            depth = max(0, depth - 1)
            out.append((i, 1, f"bracket{depth % 3}"))
            i, prev_sig = i + 1, c
            continue
        m = NUMBER.match(line, i) if (c.isdigit() or (c == "." and i + 1 < n and line[i + 1].isdigit())) else None
        if m:
            out.append((i, m.end() - i, "number"))
            i, prev_sig = m.end(), "0"
            continue
        m = IDENT.match(line, i)
        if m:
            word, end = m.group(), m.end()
            k = end
            while k < n and line[k] == " ":
                k += 1
            nxt = line[k] if k < n else ""
            kind = None
            if prev_sig.endswith("::"):
                kind = "enum" if nxt != "(" else "function"
            elif word in control:
                kind = "control"
            elif word in keywords:
                kind = "keyword"
            elif word in CPP_MACROS and dialect != "verse":
                kind = "macro"
            elif word in types or (dialect != "verse" and UE_TYPE.match(word)):
                kind = "type"
            elif prev_sig == "<" and nxt in (">", "*", ",", "&"):
                kind = "type"          # Cast<AFoo>, TArray<int32>
            elif nxt == "(":
                kind = "function"
            if kind:
                out.append((i, end - i, kind))
            i, prev_sig = end, word
            continue
        if line.startswith("::", i):
            i, prev_sig = i + 2, "::"
            continue
        i, prev_sig = i + 1, c
    return out, depth


class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document, dialect="cpp"):
        super().__init__(document)
        self.dialect = dialect
        self._fmt = {}
        self.refresh_formats()

    def set_dialect(self, dialect):
        if dialect != self.dialect:
            self.dialect = dialect
            self.rehighlight()

    def refresh_formats(self):
        def make(key, italic=False, bold=False):
            f = QTextCharFormat()
            f.setForeground(QColor(_tok(key)))
            f.setFontItalic(italic)
            if bold:
                f.setFontWeight(QFont.Bold)
            return f
        self._fmt = {k: make("syntax." + k) for k in ("keyword", "control", "type", "function", "string",
                                                        "number", "macro", "enum")}
        self._fmt["comment"] = make("syntax.comment")
        for d in range(3):
            self._fmt[f"bracket{d}"] = make(f"syntax.bracket.{d}")

    def recolor(self):
        self.refresh_formats()
        self.rehighlight()

    def highlightBlock(self, text):
        depth = max(0, self.previousBlockState())     # -1 on the first block
        spans, depth = scan_line(text, self.dialect, depth)
        for start, length, kind in spans:
            self.setFormat(start, length, self._fmt[kind])
        self.setCurrentBlockState(depth)

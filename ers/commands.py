"""Tables of extra commands and their parsing."""
import re

from .errors import hint
from .lexer import COLORS, split


# To rename a command, change only the value on the RIGHT.
NAMES = {
    # numbers
    "add": "add", "sub": "sub", "mul": "mul", "div": "div", "mod": "mod",
    "inc": "inc", "dec": "dec", "neg": "neg", "abs": "abs", "sqr": "square",
    "root": "root", "pow": "power", "min": "min", "max": "max",
    "clamp": "clamp", "dice": "dice", "swap": "swap",
    # text
    "len": "length", "join": "join", "upper": "upper", "lower": "lower",
    "tonum": "tonum", "totext": "totext", "has": "contains", "charat": "charat",
    # arrays
    "fill": "fill", "sum": "sum", "amin": "lowest", "amax": "highest",
    "sort": "sort", "reverse": "reverse", "shuffle": "shuffle",
    "find": "find", "size": "size", "copy": "copy",
    # console
    "write": "write", "newline": "newline", "goto": "goto", "title": "title",
    "bgcolor": "bgcolor", "cursor": "cursor", "beep": "beep",
    "message": "message", "pause": "pause", "exit": "exit",
    # files and time
    "save": "save", "append": "append", "load": "load", "delete": "delete",
    "exists": "exists", "time": "time", "hour": "hour", "minute": "minute",
    # loops
    "repeat": "repeat", "forever": "forever", "down": "down",
}
_BY_NAME = {name: key for key, name in NAMES.items()}

COMMANDS = ["say", "print", "ask", "inf", "constant", "define", "call", "if", "when",
            "otherwise", "else", "while", "for", "break", "continue", "return",
            "import", "include", "not", "clear", "wait", "array", "poke", "asm", "color"]
COMMANDS.append("key")
COMMANDS.extend(NAMES.values())


# Argument kinds:
#   N  number (expression)      S  string (variable or "text")
#   O  number destination       T  string destination
#   V  number being modified    U  string being modified
#   A  array name
# In a C template {0}, {1}... are arguments, {line} is the line number.
SIMPLE = {
    "add":     ("VN",   "{0} += {1};"),
    "sub":     ("VN",   "{0} -= {1};"),
    "mul":     ("VN",   "{0} *= {1};"),
    "div":     ("VN",   "{0} /= ers_nonzero({1}, {line});"),
    "mod":     ("VN",   "{0} %= ers_nonzero({1}, {line});"),
    "inc":     ("V",    "{0}++;"),
    "dec":     ("V",    "{0}--;"),
    "neg":     ("V",    "{0} = -{0};"),
    "abs":     ("V",    "{0} = abs((int){0});"),
    "sqr":     ("V",    "{0} *= {0};"),
    "root":    ("ON",   "{0} = ers_root({1});"),
    "pow":     ("ONN",  "{0} = ers_pow({1}, {2});"),
    "min":     ("ONN",  "{0} = ers_min({1}, {2});"),
    "max":     ("ONN",  "{0} = ers_max({1}, {2});"),
    "clamp":   ("VNN",  "{0} = ers_min(ers_max({0}, {1}), {2});"),
    "dice":    ("ONN",  "{0} = ers_random({1}, {2});"),
    "swap":    ("VV",   "{{ int t = {0}; {0} = {1}; {1} = t; }}"),
    "len":     ("OS",   "{0} = (int) strlen({1});"),
    "join":    ("TSS",  "ers_join({0}, {1}, {2});"),
    "upper":   ("U",    "ers_case({0}, 1);"),
    "lower":   ("U",    "ers_case({0}, 0);"),
    "tonum":   ("OS",   "{0} = atoi({1});"),
    "totext":  ("TN",   'sprintf({0}, "%d", (int)({1}));'),
    "has":     ("OSS",  "{0} = strstr({1}, {2}) != 0;"),
    "charat":  ("TSN",  "ers_charat({0}, {1}, {2});"),
    "newline": ("",     "putchar('\\n');"),
    "goto":    ("NN",   "ers_goto({0}, {1});"),
    "title":   ("S",    "ers_title({0});"),
    "cursor":  ("N",    "ers_cursor({0});"),
    "beep":    ("NN",   "ers_beep({0}, {1});"),
    "message": ("SS",   "ers_message({0}, {1});"),
    "pause":   ("",     "ers_pause();"),
    "exit":    ("",     "exit(0);"),
    "load":    ("TS",   "ers_load({0}, {1});"),
    "delete":  ("S",    "remove({0});"),
    "exists":  ("OS",   "{0} = ers_exists({1});"),
    "time":    ("O",    "{0} = (int) time(NULL);"),
    "hour":    ("O",    "{0} = ers_clock(0);"),
    "minute":  ("O",    "{0} = ers_clock(1);"),
}


# array commands: (argument kinds, C template); {n0} is the array size
ARRAYS = {
    "fill":    ("AN",  "for (int i = 0; i < {n0}; i++) {0}[i] = {1};"),
    "sum":     ("OA",  "{{ long long s = 0; for (int i = 0; i < {n1}; i++) s += {1}[i]; {0} = s; }}"),
    "amin":    ("OA",  "{{ int b = {1}[0]; for (int i = 1; i < {n1}; i++) if ((int){1}[i] < b) b = {1}[i]; {0} = b; }}"),
    "amax":    ("OA",  "{{ int b = {1}[0]; for (int i = 1; i < {n1}; i++) if ((int){1}[i] > b) b = {1}[i]; {0} = b; }}"),
    "sort":    ("A",   "for (int i = 0; i < {n0} - 1; i++) for (int j = 0; j < {n0} - 1 - i; j++) "
                       "if ({0}[j] > {0}[j + 1]) {{ int t = {0}[j]; {0}[j] = {0}[j + 1]; {0}[j + 1] = t; }}"),
    "reverse": ("A",   "for (int i = 0, j = {n0} - 1; i < j; i++, j--) {{ int t = {0}[i]; {0}[i] = {0}[j]; {0}[j] = t; }}"),
    "shuffle": ("A",   "for (int i = {n0} - 1; i > 0; i--) {{ int j = ers_random(0, i); int t = {0}[i]; {0}[i] = {0}[j]; {0}[j] = t; }}"),
    "find":    ("OAN", "{{ int w = {2}, f = -1; for (int i = 0; i < {n1}; i++) if ((int){1}[i] == w) {{ f = i; break; }} {0} = f; }}"),
    "size":    ("OA",  "{0} = {n1};"),
    "copy":    ("AA",  "for (int i = 0; i < {n0} && i < {n1}; i++) {0}[i] = {1}[i];"),
}


def _number(self, text):
    code, kind = self.expression(text)
    if kind != "int":
        self.error(f"a number is required here: {text}")
    return code


def _argument(self, kind, text):
    """Returns (C code, array size or None)."""
    if kind == "N":
        return _number(self, text), None
    if kind == "S":
        code, got = self.expression(text)
        if got != "str":
            self.error(f"text is required here: {text}")
        return code, None
    known = text in self.globals or text in (self.locals or {})
    if kind == "A":
        if self.lookup(text)[0] != "array":
            self.error(f"'{text}' is not an array")
        size = (self.arrays.get((self.func, text)) or self.arrays[(None, text)])[1]
        return f"v_{text}", size
    want = "str" if kind in "TU" else "int"
    element = re.fullmatch(r"([A-Za-z_]\w*)\s*\[.+\]", text)
    if element and want == "int":
        return _number(self, text), None
    if not re.fullmatch(r"[A-Za-z_]\w*", text, re.ASCII):
        self.error(f"a variable is required here, not '{text}'")
    if not known and kind in "OT":      # the result variable is created automatically
        self.declare(text, want)
    got, const = self.lookup(text)
    if const:
        self.error("a constant cannot be changed")
    if got != want:
        self.error(f"'{text}' must be {'a string' if want == 'str' else 'a number'}")
    return f"v_{text}", None


def _arguments(self, key, kinds, rest):
    parts, commas = split(rest)
    # min a 3, 7  -> the result variable may be separated by a space
    if commas and len(parts) == len(kinds) - 1 and kinds[0] in "OTVUA":
        head = parts[0].split(None, 1)
        if len(head) == 2:
            parts = head + parts[1:]
    # add x a + 1  -> everything after the first word is the second argument
    if not commas and len(kinds) == 2 and len(parts) > 2:
        parts = [parts[0], rest[len(parts[0]):].strip()]
    if len(parts) != len(kinds):
        self.error(f"command '{NAMES[key]}' needs this many values: {len(kinds)}, but got: {len(parts)}")
    return [_argument(self, k, p) for k, p in zip(kinds, parts)]


def _command(self, key, rest, indent):
    if key == "repeat":
        count = _number(self, rest)
        n = self.pos
        return self.loop(f"for (int r{n} = 0, e{n} = ({count}); r{n} < e{n}; r{n}++) {{", indent)
    if key == "forever":
        if rest:
            self.error(f"nothing goes after {NAMES[key]}")
        return self.loop("for (;;) {", indent)
    if key == "down":                    # down i 10 1
        parts, _ = split(rest)
        if len(parts) != 3:
            self.error(f"expected: {NAMES[key]} i 10 1")
        start, end = _number(self, parts[1]), _number(self, parts[2])
        v, _ = _argument(self, "O", parts[0])
        return self.loop(f"for ({v} = {start}; {v} >= {end}; {v}--) {{", indent)

    if key in ("write", "save", "append"):
        parts, _ = split(rest)
        out = []
        if key != "write":
            if len(parts) < 2:
                self.error(f'expected: {NAMES[key]} "file.txt", value')
            name = _argument(self, "S", parts.pop(0))[0]
            mode = "w" if key == "save" else "a"
            out = [f'{{ FILE *f = fopen({name}, "{mode}");', "if (f) {"]
        if not rest:
            self.error(f"command '{NAMES[key]}' needs a value")
        for i, part in enumerate(parts):
            code, kind = self.expression(part)
            fmt, value = ("%s", code) if kind == "str" else ("%lld", f"(long long)({code})")
            stream = "stdout" if key == "write" else "f"
            if i:
                out.append(f"fputc(' ', {stream});")
            out.append(f'fprintf({stream}, "{fmt}", {value});')
        if key != "write":
            out += ['fputc(\'\\n\', f);', "fclose(f); } }"]
        return out

    if key == "bgcolor":
        name = rest.strip('"')
        if name not in COLORS:
            self.error(f"no such color{hint(name, COLORS)}")
        return [f"ers_bgcolor({COLORS[name]});"]

    if key in SIMPLE:
        kinds, template = SIMPLE[key]
        args = _arguments(self, key, kinds, rest)
        return [template.format(*[a[0] for a in args], line=self.num)]

    kinds, template = ARRAYS[key]
    args = _arguments(self, key, kinds, rest)
    sizes = {f"n{i}": a[1] for i, a in enumerate(args) if a[1]}
    return ["{ " + template.format(*[a[0] for a in args], **sizes) + " }"]

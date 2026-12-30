"""Таблицы дополнительных команд и их разбор."""
import re

from .errors import hint
from .lexer import COLORS, split


# Переименовать команду: меняй только значение СПРАВА.
NAMES = {
    # числа
    "add": "add", "sub": "sub", "mul": "mul", "div": "div", "mod": "mod",
    "inc": "inc", "dec": "dec", "neg": "neg", "abs": "abs", "sqr": "square",
    "root": "root", "pow": "power", "min": "min", "max": "max",
    "clamp": "clamp", "dice": "dice", "swap": "swap",
    # текст
    "len": "length", "join": "join", "upper": "upper", "lower": "lower",
    "tonum": "tonum", "totext": "totext", "has": "contains", "charat": "charat",
    # массивы
    "fill": "fill", "sum": "sum", "amin": "lowest", "amax": "highest",
    "sort": "sort", "reverse": "reverse", "shuffle": "shuffle",
    "find": "find", "size": "size", "copy": "copy",
    # консоль
    "write": "write", "newline": "newline", "goto": "goto", "title": "title",
    "bgcolor": "bgcolor", "cursor": "cursor", "beep": "beep",
    "message": "message", "pause": "pause", "exit": "exit",
    # файлы и время
    "save": "save", "append": "append", "load": "load", "delete": "delete",
    "exists": "exists", "time": "time", "hour": "hour", "minute": "minute",
    # циклы
    "repeat": "repeat", "forever": "forever", "down": "down",
}
_BY_NAME = {name: key for key, name in NAMES.items()}

COMMANDS = ["say", "print", "ask", "inf", "constant", "define", "call", "if", "when",
            "otherwise", "else", "while", "for", "break", "continue", "return",
            "import", "include", "not", "clear", "wait", "array", "poke", "asm", "color"]
COMMANDS.append("key")
COMMANDS.extend(NAMES.values())


# Виды аргументов:
#   N  число (выражение)        S  строка (переменная или "текст")
#   O  куда записать число      T  куда записать строку
#   V  число, которое меняем    U  строка, которую меняем
#   A  имя массива
# В C-шаблоне {0}, {1}... это аргументы, {line} это номер строки.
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


# команды для массивов: (вид аргументов, C-шаблон); {n0} это размер массива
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
        self.error(f"здесь нужно число: {text}")
    return code


def _argument(self, kind, text):
    """Возвращает (C-код, размер массива или None)."""
    if kind == "N":
        return _number(self, text), None
    if kind == "S":
        code, got = self.expression(text)
        if got != "str":
            self.error(f"здесь нужен текст: {text}")
        return code, None
    known = text in self.globals or text in (self.locals or {})
    if kind == "A":
        if self.lookup(text)[0] != "array":
            self.error(f"'{text}' не массив")
        size = (self.arrays.get((self.func, text)) or self.arrays[(None, text)])[1]
        return f"v_{text}", size
    want = "str" if kind in "TU" else "int"
    element = re.fullmatch(r"([A-Za-z_]\w*)\s*\[.+\]", text)
    if element and want == "int":
        return _number(self, text), None
    if not re.fullmatch(r"[A-Za-z_]\w*", text, re.ASCII):
        self.error(f"здесь нужна переменная, а не '{text}'")
    if not known and kind in "OT":      # переменная для результата создаётся сама
        self.declare(text, want)
    got, const = self.lookup(text)
    if const:
        self.error("нельзя менять константу")
    if got != want:
        self.error(f"'{text}' должна быть {'строкой' if want == 'str' else 'числом'}")
    return f"v_{text}", None


def _arguments(self, key, kinds, rest):
    parts, commas = split(rest)
    # min a 3, 7  -> переменную для результата можно отделить пробелом
    if commas and len(parts) == len(kinds) - 1 and kinds[0] in "OTVUA":
        head = parts[0].split(None, 1)
        if len(head) == 2:
            parts = head + parts[1:]
    # add x a + 1  -> всё после первого слова это второй аргумент
    if not commas and len(kinds) == 2 and len(parts) > 2:
        parts = [parts[0], rest[len(parts[0]):].strip()]
    if len(parts) != len(kinds):
        self.error(f"команде '{NAMES[key]}' нужно значений: {len(kinds)}, а дано: {len(parts)}")
    return [_argument(self, k, p) for k, p in zip(kinds, parts)]


def _command(self, key, rest, indent):
    if key == "repeat":
        count = _number(self, rest)
        n = self.pos
        return self.loop(f"for (int r{n} = 0, e{n} = ({count}); r{n} < e{n}; r{n}++) {{", indent)
    if key == "forever":
        if rest:
            self.error(f"после {NAMES[key]} ничего не пишется")
        return self.loop("for (;;) {", indent)
    if key == "down":                    # down i 10 1
        parts, _ = split(rest)
        if len(parts) != 3:
            self.error(f"нужно: {NAMES[key]} i 10 1")
        start, end = _number(self, parts[1]), _number(self, parts[2])
        v, _ = _argument(self, "O", parts[0])
        return self.loop(f"for ({v} = {start}; {v} >= {end}; {v}--) {{", indent)

    if key in ("write", "save", "append"):
        parts, _ = split(rest)
        out = []
        if key != "write":
            if len(parts) < 2:
                self.error(f'нужно: {NAMES[key]} "file.txt", значение')
            name = _argument(self, "S", parts.pop(0))[0]
            mode = "w" if key == "save" else "a"
            out = [f'{{ FILE *f = fopen({name}, "{mode}");', "if (f) {"]
        if not rest:
            self.error(f"команде '{NAMES[key]}' нужно значение")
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
            self.error(f"нет такого цвета{hint(name, COLORS)}")
        return [f"ers_bgcolor({COLORS[name]});"]

    if key in SIMPLE:
        kinds, template = SIMPLE[key]
        args = _arguments(self, key, kinds, rest)
        return [template.format(*[a[0] for a in args], line=self.num)]

    kinds, template = ARRAYS[key]
    args = _arguments(self, key, kinds, rest)
    sizes = {f"n{i}": a[1] for i, a in enumerate(args) if a[1]}
    return ["{ " + template.format(*[a[0] for a in args], **sizes) + " }"]

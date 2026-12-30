import re
from pathlib import Path

from .errors import ErsError, Line
from .expressions import Expressions
from .lexer import strip_comment
from .statements import Statements

RUNTIME_FILE = Path(__file__).with_name("runtime.c")


class Compiler(Statements, Expressions):
    def __init__(self, source, path=None):
        self.lines = []          # (номер, отступ, текст)
        self.returns = {}        # имя функции -> "int" или "str"
        self.kinds = {}          # имя функции -> типы параметров
        path = Path(path).resolve() if path else None
        self.load(source, path, None, {path})
        self.pos = 0
        self.num = 0
        self.globals = {}        # имя -> (тип, константа)
        self.locals = None       # None = мы не внутри функции
        self.functions = {}      # имя -> код
        self.params = {}         # имя функции -> параметры
        self.signatures = {}
        self.func = None         # имя текущей функции
        self.ctypes = {}         # (функция, имя) -> тип в C
        self.arrays = {}         # (функция, имя) -> (тип в C, размер)
        self.includes = set()
        self.loops = 0

    def load(self, source, path, label, seen):
        for n, raw in enumerate(source.splitlines(), 1):
            raw = strip_comment(raw.expandtabs(4)).rstrip()
            text = raw.strip()
            if not text:
                continue
            num = Line(n)
            num.file = label
            self.num = num
            if re.match(r'include(\s*"|\s*$)', text):
                m = re.fullmatch(r'include\s*"([^"]+)"', text)
                if not m:
                    self.error('нужно: include "file.ers"')
                if raw != text:
                    self.error("include пишется без отступа")
                target = ((path.parent if path else Path.cwd()) / m[1]).resolve()
                if target in seen:          # каждый файл подключается один раз
                    continue
                if target.suffix.lower() != ".ers" or not target.is_file():
                    self.error(f"не найден файл '{m[1]}'")
                seen.add(target)
                self.load(target.read_text(encoding="utf-8-sig"), target, m[1], seen)
                continue
            self.lines.append((num, len(raw) - len(raw.lstrip()), text))

    def error(self, message):
        file = getattr(self.num, "file", None)
        where = f"{file}, строка" if file else "Строка"
        raise ErsError(f"{where} {self.num}: {message}")

    def decl(self, name, kind):
        if kind == "array":
            ctype, size = self.arrays[(self.func, name)]
            return f"{ctype} v_{name}[{size}] = {{0}};"
        if kind == "int":
            return f"{self.ctypes.get((self.func, name), 'int')} v_{name} = 0;"
        return f'char v_{name}[256] = "";'

    # ---------- сборка программы ----------
    def compile(self):
        self.const_values = {}
        main = []
        while self.pos < len(self.lines):
            self.num, indent, _ = self.lines[self.pos]
            if indent:
                self.error("лишний отступ")
            main += self.statement()

        decls = []
        for name, (kind, const) in self.globals.items():
            if not const:
                decls.append(self.decl(name, kind))
            elif kind == "int":
                decls.append(f"const int v_{name} = {self.const_values[name]};")
            else:
                decls.append(f"const char v_{name}[256] = {self.const_values[name]};")

        parts = ["#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>"]
        parts += [f"#include <{m}.h>" for m in sorted(self.includes)]
        parts.append(RUNTIME_FILE.read_text(encoding="utf-8"))
        parts += decls
        parts += [f"{sig};" for sig in self.signatures.values()]
        parts += list(self.functions.values())
        parts += ["int main(void) {",
                  "    srand((unsigned) time(NULL));",
                  "#ifdef _WIN32",
                  '    system("chcp 866 > nul");  /* кириллица в консоли */',
                  "#endif"] + ["    " + line for line in main] + ["    return 0;", "}"]
        return "\n".join(parts) + "\n"

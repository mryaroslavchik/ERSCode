"""Блоки и команды основного синтаксиса."""
import re

from .commands import COMMANDS, _BY_NAME, _command
from .errors import hint
from .lexer import COLORS, TYPES, split, unwrap


class Statements:
    # ---------- блоки и команды ----------
    def block(self, parent_indent):
        if self.pos >= len(self.lines) or self.lines[self.pos][1] <= parent_indent:
            self.error("после этой строки нужен блок с отступом")
        indent = self.lines[self.pos][1]
        out = []
        while self.pos < len(self.lines) and self.lines[self.pos][1] > parent_indent:
            self.num, current, _ = self.lines[self.pos]
            if current != indent:
                self.error("неровный отступ")
            out += self.statement()
        return ["    " + line for line in out]

    def next_is(self, indent, pattern):
        if self.pos < len(self.lines):
            num, current, text = self.lines[self.pos]
            if current == indent:
                match = re.fullmatch(pattern, text)
                if match:
                    self.num = num
                    self.pos += 1
                    return match
        return None

    def statement(self):
        """Одна команда: дополнительные, потом key, потом основной синтаксис."""
        self.num, indent, text = self.lines[self.pos]
        m = re.fullmatch(r"([A-Za-z_]\w*)\s*(.*)", text)
        # "min = 5" или "size[0] = 1" это обычное присваивание, а не команда
        if m and m[1] in _BY_NAME and not m[2].startswith(("=", "[")):
            self.pos += 1
            return _command(self, _BY_NAME[m[1]], unwrap(m[2].strip()), indent)
        if m := re.fullmatch(r"key\s*\(\s*([A-Za-z_]\w*)\s*\)", text):
            return self.key_statement(m[1])
        return self.base_statement()

    def key_statement(self, name):
        """key (k): читает клавишу без Enter."""
        self.pos += 1
        if name not in self.globals and name not in (self.locals or {}):
            self.declare(name, "str")
        kind, const = self.lookup(name)
        if kind != "str" or const:
            self.error("key кладёт клавишу только в строковую переменную")
        return [f"ers_key(v_{name});"]

    def base_statement(self):
        self.num, indent, text = self.lines[self.pos]
        self.pos += 1
        word, _, rest = text.partition(" ")
        rest = rest.strip()

        if m := re.fullmatch(r"(?:say|print)(?:\s+|\s*(?=\())(.+)", text):
            def _cut(s, sep):
                res, buf, depth, quote, skip = [], "", 0, False, False
                for ch in s:
                    if quote:
                        buf += ch
                        if skip:
                            skip = False
                        elif ch == "\\":
                            skip = True
                        elif ch == '"':
                            quote = False
                        continue
                    if ch == '"':
                        quote = True
                    elif ch in "([":
                        depth += 1
                    elif ch in ")]":
                        depth -= 1
                    if depth == 0 and ch == sep:
                        res.append(buf.strip())
                        buf = ""
                        continue
                    buf += ch
                res.append(buf.strip())
                return res

            parts = _cut(unwrap(m[1]), ",")
            if not parts or not any(p for p in parts):
                self.error("проверь запятые и кавычки в say/print")
            out = []
            for i, part in enumerate(parts):
                if i:
                    out.append("putchar(' ');")
                plus_parts = _cut(part, "+")
                if len(plus_parts) > 1 and all(p for p in plus_parts):
                    evaled = [self.value(p) for p in plus_parts]
                    if any(k == "str" for _, k in evaled):
                        for code, kind in evaled:
                            if kind == "str":
                                out.append(f'printf("%s", {code});')
                            else:
                                out.append(f'printf("%lld", (long long)({code}));')
                        continue
                code, kind = self.value(part)
                if kind == "str":
                    out.append(f'printf("%s", {code});')
                else:
                    out.append(f'printf("%lld", (long long)({code}));')
            return out + ["putchar('\\n');"]

        if text == "clear":
            return ["ers_clear();"]

        if word == "wait":
            code, kind = self.expression(rest)
            if kind != "int":
                self.error("wait ждёт число миллисекунд")
            return [f"ers_wait({code});"]

        if word == "array":
            m = re.fullmatch(r"(?:(int|byte|word|dword|addr)\s+)?([A-Za-z_]\w*)\s+(\w+)", rest)
            if not m:
                self.error("нужно: array nums 10  или  array byte buf 16")
            size = m[3]
            if not size.isdigit():
                size = self.const_values.get(size, "")
            if re.fullmatch(r"0[xX][0-9a-fA-F]+", size):
                size = str(int(size, 16))
            if not size.isdigit() or int(size) < 1:
                self.error("размер массива: число больше 0 или константа")
            scope = self.globals if self.locals is None else self.locals
            if m[2] in scope:
                self.error(f"'{m[2]}' уже объявлена")
            self.declare(m[2], "array")
            self.arrays[(self.func, m[2])] = (TYPES[m[1] or "int"], int(size))
            return []

        if word == "poke":
            parts = [x.strip() for x in rest.split(",")] if "," in rest else rest.split()
            if len(parts) != 2:
                self.error("нужно: poke адрес значение  (сложные части разделяй запятой)")
            addr, ak = self.expression(parts[0])
            value, vk = self.expression(parts[1])
            if ak != "int" or vk != "int":
                self.error("poke работает только с числами")
            return [f"*(volatile unsigned char *)(size_t)({addr}) = (unsigned char)({value});"]

        if m := re.fullmatch(r'asm\s+("(?:\\.|[^"\\])*")', text):
            return [f"__asm__({m[1]});"]

        if word == "color":
            name = rest.strip('"')
            if name not in COLORS:
                self.error(f"нет такого цвета{hint(name, COLORS)} Есть: {', '.join(COLORS)}")
            return [f"ers_color({COLORS[name]});"]

        if m := re.fullmatch(r'ask\s*(?:\(\s*("(?:\\.|[^"\\])*")\s*\)|("(?:\\.|[^"\\])*"))\s*(?:to\s+)?([A-Za-z_]\w*(?:\s*\[.+\])?)', text):
            prompt = m[1] or m[2]
            target_text = m[3].strip()
            out = [f'printf("%s ", {prompt}); fflush(stdout);']
            if "[" in target_text:
                target, _ = self.expression(target_text)
                return out + [f"{{ int t; ers_ask_int(&t); {target} = t; }}"]
            name = target_text
            known = name in self.globals or (self.locals is not None and name in self.locals)
            if not known:
                self.declare(name, "str")
            kind, const = self.lookup(name)
            if const:
                self.error("нельзя менять константу")
            if kind == "str":
                return out + [f"ers_ask_str(v_{name});"]
            if kind == "array":
                self.error(f"пиши ask ({name}[номер])")
            return out + [f"{{ int t; ers_ask_int(&t); v_{name} = t; }}"]

        if m := re.fullmatch(r'ask\s*(?:\(\s*([A-Za-z_]\w*(?:\s*\[.+\])?)\s*\)|([A-Za-z_]\w*(?:\s*\[.+\])?))\s*(?:\(\s*("(?:\\.|[^"\\])*")\s*\)|("(?:\\.|[^"\\])*"))', text):
            target_text = (m[1] or m[2]).strip()
            prompt = m[3] or m[4]
            out = [f'printf("%s ", {prompt}); fflush(stdout);']
            if "[" in target_text:
                target, _ = self.expression(target_text)
                return out + [f"{{ int t; ers_ask_int(&t); {target} = t; }}"]
            name = target_text
            known = name in self.globals or (self.locals is not None and name in self.locals)
            if not known:
                self.declare(name, "str")
            kind, const = self.lookup(name)
            if const:
                self.error("нельзя менять константу")
            if kind == "str":
                return out + [f"ers_ask_str(v_{name});"]
            if kind == "array":
                self.error(f"пиши ask ({name}[номер])")
            return out + [f"{{ int t; ers_ask_int(&t); v_{name} = t; }}"]

        if (m := re.fullmatch(r"ask\s*\(\s*([A-Za-z_]\w*\s*\[.+\])\s*\)", text)) or (m := re.fullmatch(r"ask\s+([A-Za-z_]\w*\s*\[.+\])", text)):
            target, _ = self.expression(m[1])
            return [f"{{ int t; ers_ask_int(&t); {target} = t; }}"]

        if (m := re.fullmatch(r"ask\s*\(\s*([A-Za-z_]\w*)\s*\)", text)) or (m := re.fullmatch(r"ask\s+([A-Za-z_]\w*)", text)):
            name = m[1]
            known = name in self.globals or (self.locals is not None and name in self.locals)
            if not known:
                self.declare(name, "str")
            kind, const = self.lookup(name)
            if const:
                self.error("нельзя менять константу")
            if kind == "str":
                return [f"ers_ask_str(v_{name});"]
            if kind == "array":
                self.error(f"пиши ask ({name}[номер])")
            return [f"{{ int t; ers_ask_int(&t); v_{name} = t; }}"]

        if word in ("inf", "constant"):
            ctype = None
            parts = rest.split()
            if word == "inf" and len(parts) >= 3 and parts[0] in TYPES:
                ctype = TYPES[parts[0]]
                rest = rest.split(None, 1)[1]
            name, _, value = rest.partition(" ")
            value = value.strip()
            if re.match(r"is\s+", value):
                value = re.sub(r"^is\s+", "", value, count=1)
            if "address" in value.split() and ctype != "size_t":
                self.error("адрес храни так: inf addr p address имя")
            if ctype:
                self.ctypes.setdefault((self.func, name), ctype)
            if not value:
                self.error(f"нужно: {word} NAME value")
            if word == "inf":
                scope = self.globals if self.locals is None else self.locals
                if name in scope and (op_m := re.fullmatch(r"([+\-*/%])\s+(.+)", value)):
                    kind, const = scope[name]
                    if const:
                        self.error(f"'{name}' уже объявлена, константу менять нельзя")
                    if kind != "int":
                        self.error("со строками математика пока не работает")
                    rhs_code, rhs_kind = self.expression(op_m[2].strip())
                    if rhs_kind != "int":
                        self.error("здесь нужно число")
                    if op_m[1] in ("/", "%"):
                        return [f"v_{name} = v_{name} {op_m[1]} ers_nonzero({rhs_code}, {self.num});"]
                    return [f"v_{name} = v_{name} {op_m[1]} ({rhs_code});"]
            called = self.call(value)
            if called:
                if word != "inf":
                    self.error("в constant нельзя вызывать функцию")
                kind = "str" if called.endswith(").s") else "int"
                self.declare(name, kind)
                return [self.assign(name, called, kind)]
            r = re.fullmatch(r"random\s+(\S+)\s+(\S+)", value)
            if r and word == "inf":
                low, lk = self.expression(r[1])
                high, hk = self.expression(r[2])
                if lk != "int" or hk != "int":
                    self.error("границы random должны быть числами")
                self.declare(name, "int")
                return [f"v_{name} = ers_random({low}, {high});"]
            code, kind = self.expression(value)
            if word == "constant":
                if self.locals is not None or indent:
                    self.error("constant пишется только без отступа, вне функций")
                if not re.fullmatch(r'"(?:\\.|[^"\\])*"|-?\s*(?:0[xX][0-9a-fA-F]+|\d+)', value):
                    self.error("значение константы: число или строка")
                self.declare(name, kind, const=True)
                self.const_values[name] = code
                return []
            self.declare(name, kind)
            return [self.assign(name, code, kind)]

        if m := re.fullmatch(r"define\s+function\s+(str\s+)?(?:\*/)?([A-Za-z_]\w*)((?:[\s,]+[A-Za-z_]\w*)*)", text):
            result, name = "str" if m[1] else "int", m[2]
            params, kinds, kind = [], [], "int"
            for w in re.findall(r"\w+", m[3]):
                if w == "str" and kind == "int":
                    kind = "str"
                    continue
                params.append(w)
                kinds.append(kind)
                kind = "int"
            if kind == "str":
                self.error("после str нужно имя параметра")
            if indent or self.locals is not None:
                self.error("функции объявляются без отступа")
            if name in self.functions:
                self.error(f"функция '{name}' уже есть")
            if len(set(params)) != len(params):
                self.error("у параметров должны быть разные имена")
            self.params[name], self.kinds[name], self.returns[name] = params, kinds, result
            self.locals = {p: (k, False) for p, k in zip(params, kinds)}
            loops, self.loops = self.loops, 0
            self.func = name
            body = self.block(indent)
            decls = [self.decl(n, k) for n, (k, _) in self.locals.items() if n not in params]
            head = []
            for p, k in zip(params, kinds):
                if k == "str":              # своя копия, чтобы её можно было менять
                    decls.append(f"char v_{p}[256];")
                    decls.append(f"ers_copy(v_{p}, a_{p});")
                    head.append(f"const char *a_{p}")
                else:
                    head.append(f"int v_{p}")
            ctype = "ers_str" if result == "str" else "int"
            end = ['ers_str r = {""};', "return r;"] if result == "str" else ["return 0;"]
            self.signatures[name] = f"{ctype} f_{name}({', '.join(head) or 'void'})"
            self.functions[name] = "\n".join(
                [self.signatures[name] + " {"] + ["    " + d for d in decls]
                + body + ["    " + e for e in end] + ["}"])
            self.locals, self.loops, self.func = None, loops, None
            return []

        if called := self.call(text):
            return [called + ";"]

        if word in ("if", "when"):
            out = [f"if ({self.condition(rest)}) {{"] + self.block(indent) + ["}"]
            while m := self.next_is(indent, r"(?:otherwise|else)\s+(?:if|when)\s+(.+)"):
                out += [f"else if ({self.condition(m[1])}) {{"] + self.block(indent) + ["}"]
            if self.next_is(indent, r"(?:otherwise|else)"):
                out += ["else {"] + self.block(indent) + ["}"]
            return out

        if word == "while":
            head = f"while ({self.condition(rest)}) {{"
            return self.loop(head, indent)

        if word == "for":
            parts, _ = split(rest)
            if len(parts) != 3 or not re.fullmatch(r"[A-Za-z_]\w*", parts[0], re.ASCII):
                self.error("нужно: for NAME ОТ ДО  (выражения бери в скобки: (n - 1))")
            start, sk = self.expression(parts[1])
            end, ek = self.expression(parts[2])
            if sk != "int" or ek != "int":
                self.error("границы for должны быть числами")
            self.declare(parts[0], "int")
            v = f"v_{parts[0]}"
            return self.loop(f"for ({v} = {start}; {v} <= {end}; {v}++) {{", indent)

        if text in ("break", "continue"):
            if not self.loops:
                self.error(f"{text} можно только внутри цикла")
            return [text + ";"]

        if word == "return":
            want = self.returns.get(self.func, "int")
            code, kind = self.value(rest or ('""' if want == "str" else "0"))
            if kind != want:
                need = "текст" if want == "str" else "число (для текста пиши define function str ...)"
                self.error(f"здесь return должен возвращать {need}")
            if want == "str":
                return [f"{{ ers_str r; ers_copy(r.s, {code}); return r; }}"]
            return [f"return {code};"]

        if m := re.fullmatch(r"import\s+([A-Za-z_]\w*)", text):
            self.includes.add(m[1])
            return []

        if m := re.fullmatch(r"([A-Za-z_]\w*\s*\[[^=]+\])\s*=\s*(.+)", text):
            target, _ = self.expression(m[1])
            code, kind = self.value(m[2])
            if kind != "int":
                self.error("в массиве можно хранить только числа")
            return [f"{target} = {code};"]

        if (m := re.fullmatch(r"([A-Za-z_]\w*)\s*=\s*(.+)", text)) or (
                m := re.fullmatch(r"([A-Za-z_]\w*)\s+is\s+(?!equal\b|notequal\b|more\b|less\b|moreequal\b|lessequal\b)(.+)", text)):
            name, rhs = m[1], m[2].strip()
            known = name in self.globals or (self.locals is not None and name in self.locals)
            if re.fullmatch(r"[A-Za-z_]\w*", rhs) and rhs not in self.globals and not (self.locals is not None and rhs in self.locals):
                code, new_kind = f'"{rhs}"', "str"
            else:
                code, new_kind = self.value(rhs)
            if not known:
                self.declare(name, new_kind)
            kind, const = self.lookup(name)
            if const:
                self.error("нельзя менять константу")
            if kind == "array":
                self.error(f"пиши {name}[номер] = значение")
            if new_kind != kind:
                self.error("тип значения не совпадает с переменной")
            return [self.assign(name, code, kind)]

        first = re.match(r"#?\w*", text)[0]
        usage = {"ask": "ask (name)", "say": 'say ("текст", name)',
                 "inf": "inf name 0", "for": "for i 1 10", "wait": "wait 1000",
                 "define": "define function name a b"}
        if first in usage:
            self.error(f"неправильно написано. Надо так: {usage[first]}")
        self.error(f"неизвестная команда: {text}{hint(first, COMMANDS)}")

    def loop(self, head, indent):
        self.loops += 1
        body = self.block(indent)
        self.loops -= 1
        return [head] + body + ["}"]

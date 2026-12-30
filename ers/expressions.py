"""Variables, expressions and conditions."""
import re

from .errors import hint
from .lexer import BITS, COMPARE, TOKEN, split


class Expressions:
    # ---------- variables and expressions ----------
    def lookup(self, name):
        if self.locals is not None and name in self.locals:
            return self.locals[name]
        if name in self.globals:
            return self.globals[name]
        known = list(self.globals) + list(self.locals or {})
        self.error(f"unknown variable '{name}'{hint(name, known)}. "
                   f'If it is text, put it in quotes: "{name}"')

    def declare(self, name, kind, const=False):
        if not re.fullmatch(r"[A-Za-z_]\w*", name, re.ASCII):
            self.error(f"bad name '{name}'")
        scope = self.globals if self.locals is None else self.locals
        if name in scope:
            old_kind, old_const = scope[name]
            if old_const or const:
                self.error(f"'{name}' is already declared, a constant cannot be changed")
            if old_kind != kind:
                self.error(f"'{name}' already has a different type")
        scope[name] = (kind, const)

    def tokenize(self, text):
        tokens, i, text = [], 0, text.rstrip()
        while i < len(text):
            match = TOKEN.match(text, i)
            if not match:
                bad = text[i:].strip()
                words = {"==": "is equal", "=": "is equal", "!=": "is notequal", ">=": "is moreequal",
                         "<=": "is lessequal", ">": "is more", "<": "is less"}
                for sign, name in words.items():
                    if bad.startswith(sign):
                        self.error(f"use '{name}' instead of '{sign}'")
                self.error(f"cannot understand '{bad}'")
            tok = match.group(1)
            if tok.startswith(("is ", "is\t")):
                tok = " ".join(tok.split())
            tokens.append(tok)
            i = match.end()
        return tokens

    def operand(self, tokens):
        """Returns (C code, type) for an expression part without a comparison."""
        if len(tokens) == 1 and tokens[0].startswith('"'):
            return tokens[0], "str"
        if len(tokens) == 1 and (tokens[0][0].isalpha() or tokens[0][0] == "_"):
            name = tokens[0]
            kind = self.lookup(name)[0]
            if kind == "array":
                self.error(f"'{name}' is an array, write {name}[index]")
            return f"v_{name}", kind
        if tokens.count("(") != tokens.count(")"):
            self.error("missing bracket")
        out, i = [], 0
        while i < len(tokens):
            t = tokens[i]
            prev = tokens[i - 1] if i else ""
            if (re.match(r"\w|\)|\]", prev) and re.match(r"\w", t)
                    and t not in BITS and prev not in BITS and prev not in ("peek", "address")):
                self.error(f"missing operator between '{prev}' and '{t}'")
            if t in ("/", "%"):
                code, i = self.primary(tokens, i + 1)
                out.append(f"{t} ers_nonzero({code}, {self.num})")
                continue
            if t == "peek":
                code, i = self.primary(tokens, i + 1)
                out.append(f"(*(volatile unsigned char *)(size_t)({code}))")
                continue
            if t == "address":
                if i + 1 >= len(tokens):
                    self.error("expected: address name")
                self.lookup(tokens[i + 1])
                out.append(f"(size_t)&v_{tokens[i + 1]}")
                i += 2
                continue
            if t in BITS:
                out.append(BITS[t])
            elif t[0].isalpha() or t[0] == "_":
                code, i = self.primary(tokens, i)
                out.append(code)
                continue
            elif t[0].isdigit():
                out.append(t if t[:2].lower() == "0x" else str(int(t)))
            elif t in ("+", "-", "*", "/", "%", "(", ")"):
                out.append(t)
            else:
                self.error(f"cannot be used here: {t}")
            i += 1
        if not out:
            self.error("empty expression")
        code = " ".join(out)
        if any(t in BITS for t in tokens):
            code = f"({code})"
        return code, "int"

    def primary(self, tokens, i):
        """A number, variable, array element or (expression)."""
        if i >= len(tokens):
            self.error("unfinished expression")
        t = tokens[i]
        if t in ("-", "bnot"):
            code, end = self.primary(tokens, i + 1)
            return f"({'-' if t == '-' else '~'}{code})", end
        if t == "peek":
            code, end = self.primary(tokens, i + 1)
            return f"(*(volatile unsigned char *)(size_t)({code}))", end
        if t == "address" and i + 1 < len(tokens):
            self.lookup(tokens[i + 1])
            return f"(size_t)&v_{tokens[i + 1]}", i + 2
        if t[0].isdigit():
            return (t if t[:2].lower() == "0x" else str(int(t))), i + 1
        if t == "(" or (i + 1 < len(tokens) and tokens[i + 1] == "["):
            start = i if t == "(" else i + 1
            opening, closing = tokens[start], ")" if t == "(" else "]"
            depth = 0
            for end in range(start, len(tokens)):
                depth += (tokens[end] == opening) - (tokens[end] == closing)
                if depth == 0:
                    break
            else:
                self.error(f"unclosed bracket {opening}")
            inner, kind = self.operand(tokens[start + 1:end])
            if kind != "int":
                self.error("brackets must contain a number")
            if t == "(":
                return f"({inner})", end + 1
            if self.lookup(t)[0] != "array":
                self.error(f"'{t}' is not an array")
            key = (self.func, t)
            size = (self.arrays.get(key) or self.arrays[(None, t)])[1]
            return f"v_{t}[ers_index({inner}, {size}, {self.num})]", end + 1
        if not (t[0].isalpha() or t[0] == "_"):
            self.error(f"a value is missing before '{t}'")
        kind = self.lookup(t)[0]
        if kind == "array":
            self.error(f"'{t}' is an array, write {t}[index]")
        if kind != "int":
            self.error("math on strings is not supported yet")
        return f"v_{t}", i + 1

    def expression(self, text):
        return self.logic(self.tokenize(text))

    def logic(self, tokens):
        """or, and, not and brackets around conditions."""
        for word, sign in (("or", "||"), ("and", "&&")):
            depth, groups = 0, [[]]
            for t in tokens:
                depth += (t in ("(", "[")) - (t in (")", "]"))
                if t == word and depth == 0:
                    groups.append([])
                else:
                    groups[-1].append(t)
            if len(groups) > 1:
                return f" {sign} ".join(f"({self.boolean(g)})" for g in groups), "int"
        if tokens and tokens[0] == "not":
            return f"!({self.boolean(tokens[1:])})", "int"
        if len(tokens) > 1 and tokens[0] == "(" and tokens[-1] == ")":
            depth = 0
            for i, t in enumerate(tokens):
                depth += (t == "(") - (t == ")")
                if depth == 0:
                    break
            words = {"and", "or", "not", *COMPARE}
            if i == len(tokens) - 1 and words.intersection(tokens):
                code, kind = self.logic(tokens[1:-1])
                return f"({code})", kind
        return self.comparison(tokens)

    def boolean(self, tokens):
        code, kind = self.logic(tokens)
        if kind != "int":
            self.error("and/or/not need conditions, for example: "
                       'name is equal "A" or name is equal "B"')
        return code

    def comparison(self, tokens):
        found = [i for i, t in enumerate(tokens) if t in COMPARE]
        if not found:
            return self.operand(tokens)
        if len(found) > 1:
            self.error("only one comparison is supported for now")
        i = found[0]
        op = COMPARE[tokens[i]]
        left, lk = self.operand(tokens[:i])
        rhs_tokens = tokens[i + 1:]
        if (lk == "str" and len(rhs_tokens) == 1
                and re.fullmatch(r"[A-Za-z_]\w*", rhs_tokens[0])
                and rhs_tokens[0] not in self.globals
                and not (self.locals is not None and rhs_tokens[0] in self.locals)):
            right, rk = f'"{rhs_tokens[0]}"', "str"
        else:
            right, rk = self.operand(rhs_tokens)
        if lk != rk:
            self.error("cannot compare a string with a number")
        if lk == "str":
            if op not in ("==", "!="):
                self.error("strings can only be compared with is equal and is notequal")
            return f"strcmp({left}, {right}) {op} 0", "int"
        return f"{left} {op} {right}", "int"

    def condition(self, text):
        m = re.fullmatch(r'\(?\s*([A-Za-z_]\w*)\s*\)?\s*("[^"]*")', text)
        if m:
            self.error(f"something is missing, write: if {m[1]} is equal {m[2]}")
        # comma-separated list of values: if gender is equal Male, male, boy
        mc = re.fullmatch(r"(.+?)\s+(is\s+(?:equal|notequal))\s+(.+,.+)", text)
        if mc and not re.search(r"\b(?:and|or)\b", mc[1]):
            lhs_text, op_word, rhs_text = mc[1].strip(), " ".join(mc[2].split()), mc[3].strip()
            op = COMPARE[op_word]
            joiner = " || " if op == "==" else " && "
            left, lk = self.operand(self.tokenize(lhs_text))
            parts, _ = split(rhs_text)
            checks = []
            for part in parts:
                part = part.strip()
                if not part:
                    continue
                if lk == "str" and re.fullmatch(r"[A-Za-z_]\w*", part):
                    in_scope = part in self.globals or (self.locals is not None and part in self.locals)
                    if in_scope:
                        right, rk = self.operand([part])
                    else:
                        right, rk = f'"{part}"', "str"
                else:
                    right, rk = self.operand(self.tokenize(part))
                if lk != rk:
                    self.error("cannot compare a string with a number")
                if lk == "str":
                    checks.append(f"strcmp({left}, {right}) {op} 0")
                else:
                    checks.append(f"{left} {op} {right}")
            if not checks:
                self.error("no values after the comparison")
            return "(" + joiner.join(checks) + ")"
        # strip brackets around the whole condition: if (x is more 1)
        tokens = self.tokenize(text)
        if len(tokens) > 2 and tokens[0] == "(" and tokens[-1] == ")":
            depth = 0
            for i, t in enumerate(tokens):
                depth += (t == "(") - (t == ")")
                if depth == 0:
                    break
            if i == len(tokens) - 1:
                text = " ".join(tokens[1:-1])
        code, kind = self.expression(text)
        if kind != "int":
            self.error("a condition cannot be a string")
        return code

    def assign(self, name, code, kind):
        if kind == "str":
            return f'ers_copy(v_{name}, {code});'
        return f"v_{name} = {code};"

    def call(self, text):
        """'call sum 2 3' or '*/sum 2 3' -> C code of the call, otherwise None."""
        m = re.fullmatch(r"(?:call\s+(?:\*/)?|\*/)([A-Za-z_]\w*)(?:\s+(.*))?", text)
        if not m:
            return None
        name, rest = m[1], (m[2] or "").strip()
        if name not in self.params:
            self.error(f"no function '{name}'{hint(name, self.params)} "
                       "A function must be declared above the call")
        kinds = self.kinds.get(name, ["int"] * len(self.params[name]))
        count = len(kinds)
        if count == 1 and rest:
            args = [rest]
        else:
            args = split(rest)[0] if rest else []
        if len(args) != count:
            self.error(f"function '{name}' needs this many values: {count}, but got: {len(args)}")
        codes = []
        for param, want, arg in zip(self.params[name], kinds, args):
            code, kind = self.value(arg)
            if kind != want:
                need = "text" if want == "str" else "a number"
                self.error(f"function '{name}': '{param}' expects {need}")
            codes.append(code)
        result = f"f_{name}({', '.join(codes)})"
        return result + ".s" if self.returns.get(name) == "str" else result

    def value(self, text):
        """Expression or function call -> (C code, type)."""
        called = self.call(text)
        if called:
            return called, "str" if called.endswith(").s") else "int"
        return self.expression(text)

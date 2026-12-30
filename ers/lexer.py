"""Разбор текста: регулярки, таблицы слов, деление на части."""
import re


TOKEN = re.compile(
    r'\s*("(?:\\.|[^"\\])*"'
    r'|is\s+(?:moreequal|lessequal|notequal|more|less|equal)\b'
    r'|0[xX][0-9a-fA-F]+|[A-Za-z_]\w*|\d+|[+\-*/%()\[\]])', re.ASCII)


COMPARE = {"is more": ">", "is less": "<", "is equal": "==", "is notequal": "!=",
           "is moreequal": ">=", "is lessequal": "<="}


TYPES = {"int": "int", "byte": "unsigned char", "word": "unsigned short",
         "dword": "unsigned int", "addr": "size_t"}


BITS = {"band": "&", "bor": "|", "bxor": "^", "shl": "<<", "shr": ">>", "bnot": "~"}


COLORS = {"black": 0, "blue": 9, "green": 10, "cyan": 11, "red": 12,
          "purple": 13, "yellow": 14, "white": 15, "reset": 7}


def strip_comment(line):
    """Убирает // комментарий, но не трогает // внутри кавычек."""
    return re.match(r'(?:"(?:\\.|[^"\\])*"|(?!//)[^"])*(?:".*)?', line)[0]


def split(text):
    """Делит аргументы по запятым (или пробелам), не трогая кавычки и скобки."""
    def cut(comma):
        parts, buf, depth, quote, skip = [], "", 0, False, False
        for ch in text:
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
            if depth == 0 and (ch == "," if comma else ch.isspace()):
                parts.append(buf.strip())
                buf = ""
                continue
            buf += ch
        parts.append(buf.strip())
        return parts if comma else [p for p in parts if p]

    parts = cut(True)
    if len(parts) > 1:
        return parts, True
    return cut(False), False


def unwrap(text):
    """(a, b) -> a, b"""
    if not (text.startswith("(") and text.endswith(")")):
        return text
    depth, quote, skip = 0, False, False
    for i, ch in enumerate(text):
        if skip:
            skip = False
            continue
        if quote and ch == "\\":
            skip = True
            continue
        if ch == '"':
            quote = not quote
        if not quote:
            depth += (ch == "(") - (ch == ")")
            if depth == 0:
                return text[1:-1].strip() if i == len(text) - 1 else text
    return text

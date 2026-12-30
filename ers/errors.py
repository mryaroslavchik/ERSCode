import difflib


class ErsError(Exception):
    pass


def hint(word, choices):
    close = difflib.get_close_matches(word, list(choices), n=1)
    return f". Может, ты имел в виду '{close[0]}'?" if close else ""


class Line(int):
    """Номер строки, который помнит, из какого он include-файла."""
    file = None

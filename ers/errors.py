import difflib


class ErsError(Exception):
    pass


def hint(word, choices):
    close = difflib.get_close_matches(word, list(choices), n=1)
    return f". Did you mean '{close[0]}'?" if close else ""


class Line(int):
    """A line number that remembers which include file it came from."""
    file = None

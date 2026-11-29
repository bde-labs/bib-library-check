import re
from typing import Dict, List, NamedTuple, Tuple

from bib_library_check.load import InputError

ENTRY_TYPES = {
    "article", "book", "booklet", "conference", "inbook", "incollection", "inproceedings",
    "manual", "mastersthesis", "misc", "phdthesis", "proceedings", "techreport", "unpublished",
}
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
KIND = re.compile(r"[A-Za-z]+")
KEY = re.compile(r"[^,{}\s]+")
NUMBER = re.compile(r"[0-9]+")
SPACE = re.compile(r"\s+")


class Entry(NamedTuple):
    key: str
    kind: str
    fields: Dict[str, str]


def show(text: str) -> str:
    cleaned = "".join(ch if " " <= ch <= "~" else "?" for ch in text)
    return cleaned if len(cleaned) <= 40 else cleaned[:40] + "..."


def fail(reason: str) -> InputError:
    return InputError("unsupported-syntax: " + reason)


def skip_space(text: str, pos: int) -> int:
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def read_braced(text: str, pos: int) -> Tuple[str, int]:
    depth = 0
    start = pos
    while pos < len(text):
        ch = text[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:pos], pos + 1
        pos += 1
    raise fail("unbalanced braces")


def read_quoted(text: str, pos: int) -> Tuple[str, int]:
    depth = 0
    start = pos
    pos += 1
    while pos < len(text):
        ch = text[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise fail("unbalanced braces")
        elif ch == '"' and depth == 0:
            return text[start + 1:pos], pos + 1
        pos += 1
    raise fail("unterminated string")


def read_value(text: str, pos: int) -> Tuple[str, int]:
    if pos >= len(text):
        raise fail("bad field")
    if text[pos] == "{":
        return read_braced(text, pos)
    if text[pos] == '"':
        return read_quoted(text, pos)
    m = NUMBER.match(text, pos)
    if m:
        return m.group(0), m.end()
    raise fail("macro value")


def next_entry(text: str, pos: int) -> int:
    line_start = text.rfind("\n", 0, pos) + 1
    line_has_text = bool(text[line_start:pos].strip())
    while pos < len(text):
        if text[pos] == "%" and not line_has_text:
            end = text.find("\n", pos)
            pos = len(text) if end < 0 else end + 1
            line_has_text = False
            continue
        if text[pos] == "@":
            m = KIND.match(text, pos + 1)
            if m:
                end = skip_space(text, m.end())
                # Entry-like syntax wins over an email-like local part.
                if (pos > 0 and (text[pos - 1].isalnum() or text[pos - 1] in "._%+-")
                        and (end >= len(text) or text[end] not in "{(")):
                    pos = m.end()
                    line_has_text = True
                    continue
                if m.group(0).lower() in ENTRY_TYPES or (end < len(text) and text[end] in "{("):
                    return pos
        if text[pos] == "\n":
            line_has_text = False
        elif not text[pos].isspace():
            line_has_text = True
        pos += 1
    return -1


def parse_bib(text: str) -> List[Entry]:
    entries: List[Entry] = []
    pos = next_entry(text, 0)
    while pos != -1:
        m = KIND.match(text, pos + 1)
        if not m:
            raise fail("bad entry")
        kind = m.group(0).lower()
        pos = skip_space(text, m.end())
        if pos < len(text) and text[pos] == "(":
            raise fail("parentheses around an entry")
        if kind not in ENTRY_TYPES:
            raise fail("entry type @%s" % show(kind))
        if pos >= len(text) or text[pos] != "{":
            raise fail("bad entry")
        pos = skip_space(text, pos + 1)
        km = KEY.match(text, pos)
        if not km:
            raise fail("bad entry")
        key = km.group(0)
        pos = skip_space(text, km.end())
        if pos >= len(text) or text[pos] != ",":
            raise fail("bad entry")
        pos += 1
        fields: Dict[str, str] = {}
        while True:
            pos = skip_space(text, pos)
            if pos >= len(text):
                raise fail("unbalanced braces")
            if text[pos] == "}":
                pos += 1
                break
            nm = NAME.match(text, pos)
            if not nm:
                raise fail("bad field")
            pos = skip_space(text, nm.end())
            if pos >= len(text) or text[pos] != "=":
                raise fail("bad field")
            pos = skip_space(text, pos + 1)
            value, pos = read_value(text, pos)
            pos = skip_space(text, pos)
            if pos < len(text) and text[pos] == "#":
                raise fail("# concatenation")
            name = nm.group(0).lower()
            if name not in fields:
                fields[name] = SPACE.sub(" ", value).strip()
            if pos < len(text) and text[pos] == ",":
                pos += 1
            elif pos < len(text) and text[pos] == "}":
                pass
            else:
                raise fail("expected , or }")
        entries.append(Entry(key, kind, fields))
        pos = next_entry(text, pos)
    if not entries:
        raise InputError("no entries found")
    return entries

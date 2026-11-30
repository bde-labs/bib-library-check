import json
import re
import unicodedata
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

from bib_library_check.load import InputError

DOI_PREFIX = re.compile(r"\A(?:https?://(?:dx\.)?doi\.org/|doi:)", re.IGNORECASE)
ARXIV_DOI = re.compile(r"\A10\.48550/arxiv\.(.+)\Z", re.IGNORECASE)
ARXIV_URL = re.compile(r"\Ahttps?://(?:(?:www|export)\.)?arxiv\.org(?::[0-9]{1,5})?/(abs|pdf)/([^\s?#]+)(?:\?[^\s#]*)?(?:#[^\s]*)?\Z", re.IGNORECASE)
VERSION = re.compile(r"v[0-9]+\Z")
# Active lowercase classes from arXiv's taxonomy. The class is metadata;
# the archive and sequence uniquely identify the pre-2007 article.
# https://github.com/arXiv/arxiv-canonical/blob/develop/schema-extended/Taxonomy.json
LEGACY_SUBJECT_CLASSES = {
    "physics": frozenset("acc-ph ao-ph app-ph atm-clus atom-ph bio-ph chem-ph class-ph comp-ph data-an ed-ph flu-dyn gen-ph geo-ph hist-ph ins-det med-ph optics plasm-ph pop-ph soc-ph space-ph".split()),
    "cond-mat": frozenset("dis-nn mes-hall mtrl-sci other quant-gas soft stat-mech str-el supr-con".split()),
}
# Two-letter legacy classes. LA and SC are retired math classes documented
# in https://info.arxiv.org/help/math/index.html.
LEGACY_SUBJECT_CLASSES.update({
    'math': frozenset('AC AG AP AT CA CO CT CV DG DS FA GM GN GR GT HO IT KT LA LO MG MP NA NT OA OC PR QA RA RT SC SG SP ST'.split()),
    'cs': frozenset('AI AR CC CE CG CL CR CV CY DB DC DL DM DS ET FL GL GR GT HC IR IT LG LO MA MM MS NA NE NI OH OS PF PL RO SC SD SE SI SY'.split()),
    'nlin': frozenset('AO CD CG PS SI'.split()),
    'q-bio': frozenset('BM CB GN MN NC OT PE QM SC TO'.split()),
})
LEGACY_CLASS_PATTERN = "(?:" + "|".join(
    re.escape(archive) + r"\.(?:" + "|".join(map(re.escape, sorted(classes))) + ")"
    for archive, classes in sorted(LEGACY_SUBJECT_CLASSES.items())
) + ")"


class Record(NamedTuple):
    title: str
    title_norm: str
    doi: str
    arxiv: List[str]
    families: Set[str]
    families_without_particle: Set[str]
    canonical_families: Set[str]


def normalize(text: str) -> str:
    cleaned = re.sub(r"\\[A-Za-z]+", "", text)
    cleaned = cleaned.replace("{", "").replace("}", "")
    cleaned = unicodedata.normalize("NFKC", cleaned).casefold()
    return re.sub(r"[\W_]+", " ", cleaned).strip()


# TeX accents and letter commands used in personal and corporate names.
# Unknown commands keep the existing normalize() behavior.
TEX_LETTERS = {'AA': 'Å', 'aa': 'å', 'AE': 'Æ', 'ae': 'æ', 'OE': 'Œ', 'oe': 'œ',
               'O': 'Ø', 'o': 'ø', 'L': 'Ł', 'l': 'ł', 'ss': 'ß', 'i': 'ı', 'j': 'ȷ'}
TEX_ACCENTS = {'"': '\u0308', "'": '\u0301', '`': '\u0300', '^': '\u0302',
               '~': '\u0303', '=': '\u0304', '.': '\u0307', 'u': '\u0306',
               'v': '\u030c', 'H': '\u030b', 'c': '\u0327', 'k': '\u0328',
               'b': '\u0331', 'd': '\u0323', 'r': '\u030a'}
TEX_ACCENT = re.compile(r"""\\(["'`^~=.]|[uvHckbdr](?=\s|\{|\\))\s*(?:\{\s*(?:\\([ij])|([A-Za-z]))\s*\}|\\([ij])(?![A-Za-z])|([A-Za-z]))""")
TEX_LETTER = re.compile(r"\\(AA|aa|AE|ae|OE|oe|O|o|L|l|ss|i|j)(?![A-Za-z])(?:\{\}|[ \t]+)?")


def decode_tex_name(text: str) -> str:
    def accent(match: re.Match) -> str:
        base = next(group for group in match.groups()[1:] if group is not None)
        return unicodedata.normalize('NFC', base + TEX_ACCENTS[match.group(1)])
    text = TEX_ACCENT.sub(accent, text)
    return TEX_LETTER.sub(lambda match: TEX_LETTERS[match.group(1)], text)


def normalize_family(text: str) -> str:
    return normalize(decode_tex_name(text))


def ascii_lower(text: str) -> str:
    return "".join(ch.lower() if "A" <= ch <= "Z" else ch for ch in text)


def clean_doi(text: str) -> str:
    # Remove only balanced braces enclosing the whole DOI. Record matching
    # delimiters in one pass so deeply nested values remain linear time.
    start, end = 0, len(text)
    stack = []  # type: List[int]
    pairs = {}  # type: Dict[int, int]
    escaped = False
    for i, char in enumerate(text):
        if char == "\\":
            escaped = not escaped
            continue
        if not escaped:
            if char == "{":
                stack.append(i)
            elif char == "}" and stack:
                pairs[stack.pop()] = i
        escaped = False
    while True:
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start < end and text[start] == "{" and pairs.get(start) == end - 1:
            start += 1
            end -= 1
        else:
            break
    return DOI_PREFIX.sub("", text[start:end], count=1).strip()


def strip_version(arxiv_id: str) -> str:
    value = VERSION.sub("", arxiv_id)
    # Do not remove unknown subject classes: doing so can falsely match a work.
    match = re.fullmatch(r"(" + LEGACY_CLASS_PATTERN + r")/([0-9]{7})", value, re.IGNORECASE)
    if match:
        return match.group(1).split(".", 1)[0] + "/" + match.group(2)
    return value


def arxiv_from_doi(doi: str) -> Optional[str]:
    m = ARXIV_DOI.match(doi)
    return m.group(1) if m else None


def arxiv_from_url(url: str) -> Optional[str]:
    match = ARXIV_URL.fullmatch(url)
    if not match:
        return None
    value = match.group(2)
    if match.group(1).lower() == 'pdf' and value.lower().endswith('.pdf'):
        value = value[:-4]
    return value


def text_field(item: Dict[str, object], name: str) -> str:
    value = item.get(name)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise InputError("library item has a wrong field type")
    return value


def family_names(item: Dict[str, object]) -> Tuple[Set[str], Set[str], Set[str]]:
    authors = item.get("author")
    if authors is None:
        return set(), set(), set()
    if not isinstance(authors, list):
        raise InputError("library item has a wrong field type")
    found: Set[str] = set()
    without_particle: Set[str] = set()
    canonical: Set[str] = set()
    for author in authors:
        if not isinstance(author, dict):
            raise InputError("library item has a wrong field type")
        family = text_field(author, "family")
        literal = text_field(author, "literal")
        name = normalize_family(family if family else literal)
        if name:
            found.add(name)
        if family:
            particle = text_field(author, "non-dropping-particle")
            if particle:
                found.add(normalize_family(particle + " " + family))
                canonical.add(normalize_family(particle + " " + family))
            elif name:
                without_particle.add(name)
                canonical.add(name)
        elif name:
            canonical.add(name)
    return found, without_particle, canonical


def load_library(text: str) -> List[Record]:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise InputError("library is not valid JSON")
    if not isinstance(data, list):
        raise InputError("library is not a JSON list")
    records: List[Record] = []
    for item in data:
        if not isinstance(item, dict):
            raise InputError("library item is not an object")
        title = text_field(item, "title")
        doi = clean_doi(text_field(item, "DOI"))
        ids: List[str] = []
        from_doi = arxiv_from_doi(doi)
        from_url = arxiv_from_url(text_field(item, "URL"))
        for found in (from_doi, from_url):
            if found:
                ids.append(ascii_lower(strip_version(found)))
        families, without_particle, canonical = family_names(item)
        records.append(Record(title, normalize(title), ascii_lower(doi), ids, families, without_particle, canonical))
    return records

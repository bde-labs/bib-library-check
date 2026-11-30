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
        name = normalize(family if family else literal)
        if name:
            found.add(name)
        if family:
            particle = text_field(author, "non-dropping-particle")
            if particle:
                found.add(normalize(particle + " " + family))
                canonical.add(normalize(particle + " " + family))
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

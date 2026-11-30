import re
from typing import Dict, List, NamedTuple, Optional, Tuple

from bib_library_check.bibtex import Entry, show
from bib_library_check.library import (
    Record,
    LEGACY_CLASS_PATTERN,
    ascii_lower,
    arxiv_from_doi,
    arxiv_from_url,
    clean_doi,
    decode_tex_name,
    normalize,
    normalize_family,
    strip_version,
)

XRUN = re.compile(r"(?<![A-Za-z])[Xx]{3,}(?![A-Za-z])")
NEW_ID = re.compile(r"\A([0-9]{2})([0-9]{2})\.([0-9]+)(?:v([0-9]+))?\Z")
# Pre-April-2007 archives, including retired archives. Source:
# https://github.com/arXiv/arxiv-base/blob/develop/arxiv/taxonomy/definitions.py
LEGACY_ARCHIVES = frozenset((
    'acc-phys', 'adap-org', 'alg-geom', 'ao-sci', 'astro-ph', 'atom-ph',
    'bayes-an', 'chao-dyn', 'chem-ph', 'cmp-lg', 'comp-gas', 'cond-mat',
    'cs', 'dg-ga', 'funct-an', 'gr-qc', 'hep-ex', 'hep-lat', 'hep-ph',
    'hep-th', 'math', 'math-ph', 'mtrl-th', 'nlin', 'nucl-ex', 'nucl-th',
    'patt-sol', 'physics', 'plasm-ph', 'q-alg', 'q-bio', 'quant-ph',
    'solv-int', 'supr-con',
))
LEGACY_ARCHIVE_PATTERN = '(?:' + '|'.join(map(re.escape, sorted(LEGACY_ARCHIVES))) + ')'
OLD_ID = re.compile(r"\A(?:" + LEGACY_CLASS_PATTERN + r"|" + LEGACY_ARCHIVE_PATTERN + r")/[0-9]{7}(?:v([0-9]+))?\Z")
ARXIV_PREFIX = re.compile(r"\Aarxiv:", re.IGNORECASE)
PLACEHOLDER_NAMES = {"Firstname Lastname", "First Last", "Lastname, Firstname", "Last, First"}
SPACE = re.compile(r"\s+")
LETTER_COMMANDS = {"AA", "aa", "AE", "ae", "OE", "oe", "O", "o", "L", "l", "ss", "i", "j"}
PARTICLES = frozenset(('al', 'bin', 'da', 'das', 'de', 'del', 'della', 'den', 'der', 'di', 'dos', 'du', 'ibn', 'la', 'le', 'ten', 'ter', 'van', 'von', 'y'))
MAX_SHARED_IDENTIFIER_RECORDS = 128


class Line(NamedTuple):
    info: bool
    rule: str
    key: str
    detail: str


def id_problem(raw: str) -> Optional[str]:
    if XRUN.search(raw):
        return "placeholder digits (three or more X)"
    m = NEW_ID.match(raw)
    if m:
        month = int(m.group(2))
        yymm = int(m.group(1) + m.group(2))
        if month < 1 or month > 12:
            return "month is not 01 to 12"
        if yymm >= 1501:
            if len(m.group(3)) != 5:
                return "number must have 5 digits from 1501"
        elif 704 <= yymm <= 1412:
            if len(m.group(3)) != 4:
                return "number must have 4 digits from 0704 to 1412"
        else:
            return "arXiv ids start at 0704"
        if m.group(4) is not None and not m.group(4).strip("0"):
            return "version v0 is not allowed"
        return None
    m = OLD_ID.match(raw)
    if m:
        date = raw.split('/', 1)[1][:4]
        month = int(date[2:4])
        if month < 1 or month > 12:
            return "month is not 01 to 12"
        if 9000 <= int(date) < 9107:
            return "old-style arXiv ids start at 9107"
        if 704 <= int(date) < 9000:
            return "old-style arXiv ids end at 0703"
        if m.group(1) is not None and not m.group(1).strip("0"):
            return "version v0 is not allowed"
        return None
    return "not an arXiv identifier"


def author_names(value: str) -> List[str]:
    value = SPACE.sub(" ", value)
    names: List[str] = []
    start = depth = i = 0
    while i < len(value):
        if value[i] == "\\" and i + 1 < len(value):
            i += 2
            continue
        if value[i] == "{":
            depth += 1
        elif value[i] == "}":
            depth = max(0, depth - 1)
        elif depth == 0 and value.startswith(" and ", i):
            names.append(value[start:i].strip())
            i += 5
            start = i
            continue
        i += 1
    names.append(value[start:].strip())
    return [name for name in names if name and name != "others"]


def first_letter(word: str) -> str:
    # Some TeX commands are letters; accent and formatting commands are not.
    visible = re.sub(r"\\([A-Za-z]+)",
                     lambda match: match.group(1) if match.group(1) in LETTER_COMMANDS else "", word)
    return next((char for char in visible if char.isalpha()), "")


def family_of(name: str) -> str:
    if name.startswith("{") and name.endswith("}"):
        depth = 0
        i = 0
        while i < len(name):
            char = name[i]
            if char == "\\" and i + 1 < len(name):
                i += 2
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    if i == len(name) - 1:
                        return name[1:-1]
                    break
            i += 1
    if "," in name:
        return name.split(",", 1)[0]
    # In the no-comma BibTeX form, a lowercase particle starts the family
    # name. Keep braced words together when looking for that particle.
    words = []  # type: List[str]
    start = depth = 0
    for i, char in enumerate(name):
        if char == "{":
            depth += 1
        elif char == "}":
            depth = max(0, depth - 1)
        elif char.isspace() and depth == 0:
            if start < i:
                words.append(name[start:i])
            start = i + 1
    if start < len(name):
        words.append(name[start:])
    for i, word in enumerate(words[:-1]):
        letter = first_letter(word)
        if letter and letter.islower():
            return " ".join(words[i:])
    return words[-1] if words else ""


def is_arxiv_eprint(fields: Dict[str, str]) -> bool:
    """Keep unqualified eprints compatible; honor explicit archive metadata."""
    archives = [fields[name].replace('{', '').replace('}', '').strip().lower()
                for name in ("archiveprefix", "eprinttype")
                if name in fields and fields[name].strip()]
    return all(archive == "arxiv" for archive in archives)


def arxiv_ids(fields: Dict[str, str]) -> List[str]:
    found: List[str] = []
    if "eprint" in fields and is_arxiv_eprint(fields):
        found.append(ARXIV_PREFIX.sub("", fields["eprint"].strip(), count=1))
    if "doi" in fields:
        from_doi = arxiv_from_doi(clean_doi(fields["doi"]))
        if from_doi:
            found.append(from_doi)
    if "url" in fields:
        from_url = arxiv_from_url(fields["url"])
        if from_url:
            found.append(from_url)
    return found


def id_lines(entry: Entry) -> List[Line]:
    out: List[Line] = []
    key = entry.key
    fields = entry.fields
    if "eprint" in fields and is_arxiv_eprint(fields):
        raw = ARXIV_PREFIX.sub("", fields["eprint"].strip(), count=1)
        problem = id_problem(raw)
        if problem:
            out.append(Line(False, "placeholder-or-malformed-id", key, "eprint %s: %s" % (show(raw), problem)))
        elif OLD_ID.match(raw):
            out.append(Line(True, "old-style-id", key, "eprint %s is an old-style arXiv id" % show(raw)))
    if "doi" in fields:
        doi = clean_doi(fields["doi"])
        problem = None
        inner = None
        if SPACE.search(doi):
            problem = "DOI has whitespace"
        elif XRUN.search(doi):
            problem = "placeholder digits (three or more X)"
        elif "/" not in doi:
            problem = 'DOI has no "/"'
        elif doi.split("/", 1)[0] == "":
            problem = 'DOI has an empty prefix before "/"'
        elif doi.split("/", 1)[1] == "":
            problem = 'DOI has an empty suffix after "/"'
        else:
            inner = arxiv_from_doi(doi)
            if inner:
                problem = id_problem(inner)
        if problem:
            out.append(Line(False, "placeholder-or-malformed-id", key, "doi %s: %s" % (show(doi), problem)))
        elif not doi.startswith("10."):
            out.append(Line(True, "non-10-prefix", key, "doi %s does not start with 10." % show(doi)))
        elif inner and OLD_ID.match(inner):
            out.append(Line(True, "old-style-id", key, "doi %s is an old-style arXiv id" % show(inner)))
    if "url" in fields:
        inner = arxiv_from_url(fields["url"])
        if inner:
            problem = id_problem(inner)
            if problem:
                out.append(Line(False, "placeholder-or-malformed-id", key, "url %s: %s" % (show(inner), problem)))
            elif OLD_ID.match(inner):
                out.append(Line(True, "old-style-id", key, "url %s is an old-style arXiv id" % show(inner)))
    if "author" in fields:
        for name in author_names(fields["author"]):
            if name in PLACEHOLDER_NAMES:
                out.append(Line(False, "placeholder-or-malformed-id", key, "author %s: placeholder name" % show(name)))
                break
    return out


class LibraryIndex:
    def __init__(self, records: List[Record]):
        self.records = records
        self.dois = {}  # type: Dict[str, List[int]]
        self.arxiv = {}  # type: Dict[str, List[int]]
        self.titles = {}  # type: Dict[str, List[int]]
        for index, record in enumerate(records):
            if record.doi:
                self.dois.setdefault(record.doi, []).append(index)
            for value in set(record.arxiv):
                self.arxiv.setdefault(value, []).append(index)
            if record.title_norm:
                self.titles.setdefault(record.title_norm, []).append(index)

    def find(self, entry: Entry) -> Tuple[List[int], Optional[str]]:
        doi = ascii_lower(clean_doi(entry.fields.get("doi", "")))
        if doi and doi in self.dois:
            return self.dois[doi], "doi " + show(doi)
        for raw in arxiv_ids(entry.fields):
            wanted = ascii_lower(strip_version(raw))
            if wanted in self.arxiv:
                return self.arxiv[wanted], "arXiv id " + show(wanted)
        title = normalize(entry.fields.get("title", ""))
        return self.titles.get(title, []), None


def match_record(entry: Entry, records: List[Record]) -> Tuple[List[Record], Optional[str]]:
    index = LibraryIndex(records)
    indexes, via = index.find(entry)
    return [records[i] for i in indexes], via


def compatible_authors(left: Record, right: Record) -> bool:
    if not left.canonical_families or not right.canonical_families:
        return True
    def with_particle(full: str, short: str) -> bool:
        if not full.endswith(' ' + short):
            return False
        prefix = full[:-(len(short) + 1)].split()
        return bool(prefix) and all(word in PARTICLES for word in prefix)
    def same(a: str, b: str) -> bool:
        return (a == b or (a in left.families_without_particle and with_particle(b, a))
                or (b in right.families_without_particle and with_particle(a, b)))
    return (all(any(same(a, b) for b in right.canonical_families) for a in left.canonical_families)
            and all(any(same(a, b) for a in left.canonical_families) for b in right.canonical_families))


def entry_lines(entry: Entry, records: List[Record], index: Optional[LibraryIndex] = None) -> Tuple[List[Line], bool]:
    lines = id_lines(entry)
    if index is None:
        index = LibraryIndex(records)
    candidate_indexes, via = index.find(entry)
    mismatch = False
    if not candidate_indexes:
        lines.append(Line(False, "not-in-library", entry.key, "no library record has this DOI, arXiv id or title"))
        return lines, mismatch
    # A large shared key cannot be reconciled safely. Stop before copying its
    # match set for each entry; this also bounds duplicate-heavy inputs.
    if len(candidate_indexes) > MAX_SHARED_IDENTIFIER_RECORDS:
        label = via or ("title " + show(entry.fields.get("title", "")))
        lines.append(Line(False, "identifier-ambiguous", entry.key,
                          "%s matches too many library records to reconcile" % label))
        return lines, mismatch
    candidates = [records[i] for i in candidate_indexes]
    # Use record indexes instead of record equality: duplicate records may
    # have identical fields, while two identifiers can each match several.
    identifier_matches = []  # type: List[Tuple[str, set]]
    doi = ascii_lower(clean_doi(entry.fields.get("doi", "")))
    if doi:
        matches = index.dois.get(doi, ())
        if len(matches) > MAX_SHARED_IDENTIFIER_RECORDS:
            lines.append(Line(False, "identifier-ambiguous", entry.key,
                              "doi %s matches too many library records to reconcile" % show(doi)))
            return lines, mismatch
        indexes = set(matches)
        if indexes:
            identifier_matches.append(("doi " + show(doi), indexes))
    seen = set()  # type: set
    for raw in arxiv_ids(entry.fields):
        if id_problem(raw):
            continue
        wanted = ascii_lower(strip_version(raw))
        if wanted in seen:
            continue
        seen.add(wanted)
        matches = index.arxiv.get(wanted, ())
        if len(matches) > MAX_SHARED_IDENTIFIER_RECORDS:
            lines.append(Line(False, "identifier-ambiguous", entry.key,
                              "arXiv id %s matches too many library records to reconcile" % show(wanted)))
            return lines, mismatch
        indexes = set(matches)
        if indexes:
            identifier_matches.append(("arXiv id " + show(wanted), indexes))
    # Reconcile every identifier's full match set, including secondary IDs.
    # A shared record does not make other contradictory matches harmless.
    for label, indexes in identifier_matches:
        if label == via or len(indexes) <= 1:
            continue
        matched = [records[i] for i in indexes]
        titles = {item.title_norm for item in matched if item.title_norm}
        conflict = any(not compatible_authors(left, right)
                       for i, left in enumerate(matched) for right in matched[i+1:])
        if len(titles) > 1 or conflict:
            lines.append(Line(False, "identifier-ambiguous", entry.key,
                              "%s matches multiple library records that cannot be reconciled" % label))
            return lines, mismatch
    if len(seen) > 1:
        lines.append(Line(False, "identifier-mismatch", entry.key,
                          "entry supplies different arXiv identifiers: " + ", ".join(show(value) for value in sorted(seen))))
    elif len(identifier_matches) > 1:
        # Separate CSL records can describe the same work. Only reconcile
        # records with the same nonempty title and author families.
        def identities(indexes: set) -> set:
            result = set()  # type: set
            for index in indexes:
                item = records[index]
                result.add(("record", index))
                if item.title_norm and item.canonical_families:
                    result.add(("work", item.title_norm, tuple(sorted(item.canonical_families))))
            return result
        shared = set.intersection(*(identities(indexes) for _, indexes in identifier_matches))
        if not shared:
            descriptions = ", ".join(label for label, _ in identifier_matches)
            uncertain = any(not records[index].title_norm or not records[index].families
                            for _, indexes in identifier_matches for index in indexes)
            rule = "identifier-ambiguous" if uncertain else "identifier-mismatch"
            detail = ("%s match separate library records without enough metadata to reconcile" if uncertain
                      else "%s match different library records")
            lines.append(Line(False, rule, entry.key, detail % descriptions))
    # Do not pick an arbitrary record when a shared identifier has
    # conflicting known metadata. This must not depend on order.
    if len(candidates) > 1:
        label = via or ("title " + show(entry.fields.get("title", "")))
        if len(candidates) > MAX_SHARED_IDENTIFIER_RECORDS:
            lines.append(Line(False, "identifier-ambiguous", entry.key,
                              "%s matches too many library records to reconcile" % label))
            return lines, mismatch
        titles = {item.title_norm for item in candidates if item.title_norm}
        author_conflict = any(not compatible_authors(left, right)
                              for i, left in enumerate(candidates) for right in candidates[i+1:])
        incomplete_title_match = via is None and any(not item.canonical_families for item in candidates)
        if len(titles) > 1 or author_conflict or incomplete_title_match:
            lines.append(Line(False, "identifier-ambiguous", entry.key,
                              "%s matches multiple library records that cannot be reconciled" % label))
            return lines, mismatch
    record = max(candidates, key=lambda item: (bool(item.title_norm), len(item.canonical_families), len(item.families),
                                               tuple(sorted(item.families)), tuple(sorted(item.families_without_particle))))
    if len(candidates) > 1:
        record = record._replace(families=set().union(*(item.families for item in candidates)),
                                 families_without_particle=set().union(*(item.families_without_particle for item in candidates)))
    title = entry.fields.get("title", "")
    if via is not None and record.title_norm and normalize(title) != record.title_norm:
        lines.append(Line(False, "identifier-mismatch", entry.key,
                          '%s belongs to "%s", but the entry title is "%s"' % (via, show(record.title), show(title))))
    if "author" in entry.fields:
        families = []
        for name in author_names(entry.fields["author"]):
            name = decode_tex_name(name)
            family = family_of(name)
            normalized = normalize_family(family)
            # Preserve matches to CSL records that omit a no-comma particle.
            words = family.split()
            corporate = name.startswith("{") and name.endswith("}") and family == name[1:-1]
            fallback = (normalize_family(words[-1]) if "," not in name and not corporate and len(words) > 1
                        and first_letter(words[0]).islower() else "")
            families.append((normalized, fallback))
        if families:
            absent = len([f for f, fallback in families
                          if f not in record.families and (not fallback or fallback not in record.families_without_particle)])
            if absent * 2 >= len(families):
                mismatch = True
                lines.append(Line(False, "author-mismatch", entry.key,
                                  "%d of %d author family names are not in the library record" % (absent, len(families))))
    return lines, mismatch


def analyze(entries: List[Entry], records: List[Record]) -> List[Line]:
    out: List[Line] = []
    mismatches = 0
    index = LibraryIndex(records)
    for entry in entries:
        lines, mismatch = entry_lines(entry, records, index)
        out.extend(lines)
        if mismatch:
            mismatches += 1
    if mismatches >= 3:
        out.append(Line(False, "author-rule-b", "", "%d entries have 50%% or more author family names missing from the library (EMNLP 2026 criterion (b))" % mismatches))
    return out

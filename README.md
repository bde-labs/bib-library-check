# bib-library-check

Check every reference in a `.bib` file against your own CSL-JSON library: malformed IDs, swapped DOIs and author drift.

[![Checks](https://github.com/bde-labs/bib-library-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/bib-library-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

Compare a BibTeX file with a supplied CSL-JSON library offline.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/bib-library-check bib-library-check REFS.bib LIBRARY.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/bib-library-check
bib-library-check REFS.bib LIBRARY.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/bib-library-check.git && cd bib-library-check
python3 -B -m bib_library_check.cli samples/clean.bib samples/library.json
bash check
```

Output of `python3 -B -m bib_library_check.cli samples/clean.bib samples/library.json` (exit code 0):

```text
summary: 0 findings, 0 info, 4 entries
```

Part of the output of `python3 -B -m bib_library_check.cli samples/bad.bib samples/library.json` (exit code 1):

```text
ghost1: placeholder-or-malformed-id: eprint 2305.XXXX: placeholder digits (three or more X)
ghost1: not-in-library: no library record has this DOI, arXiv id or title
hijack: identifier-mismatch: doi 10.1000/lake.2024.001 belongs to "Tidal Mixing in Small Lakes", but the entry title is "Quantum Gravity for Cats"
authors3: author-mismatch: 3 of 3 author family names are not in the library record
oldid: info old-style-id: eprint hep-th/9901001 is an old-style arXiv id
...
summary: 20 findings, 2 info, 13 entries
```

## Usage

From this directory run:

```sh
python3 -B -m bib_library_check.cli samples/clean.bib samples/library.json
```

Replace the two sample paths with your `.bib` file and a JSON list of CSL records. Inputs are read only, at most 1 MiB each, and must be UTF-8. Both files are read before the BibTeX is parsed, so a library read error can be reported before a BibTeX syntax error. The tool cannot prove that a reference exists. A reference missing from the library may still be real. A clean result means only that the `.bib` agrees with the library you supplied.

The comparison tries DOI, arXiv ID, then title. Only the `DOI` and `URL` of library records are read for identifiers; how reference managers store arXiv IDs in `number` or `note` was not surveyed. Title normalization removes backslash commands, then braces, applies Unicode NFKC and casefolding, replaces each run of other characters with one space, and trims whitespace. Accent macros such as `\'e` inside braces are not decoded, so titles containing them may not match.

The supported BibTeX subset uses brace-delimited entries of type `article`, `book`, `booklet`, `conference`, `inbook`, `incollection`, `inproceedings`, `manual`, `mastersthesis`, `misc`, `phdthesis`, `proceedings`, `techreport`, or `unpublished`. Fields use braced or quoted values or bare ASCII numbers. Nested braces are supported; the first duplicate field wins. Text between entries is ignored. Parenthesized entries, macros, concatenation, `@string`, `@preamble`, and `@comment` are unsupported. Unsupported syntax exits 2 with `unsupported-syntax`.

Supplied identifiers that match separate library records are checked for conflicts. Separate records with the same normalized title and author families are treated as the same work; missing metadata makes reconciliation ambiguous.

When one identifier matches multiple records, contradictory titles or author families are reported as ambiguous. Compatible and complementary metadata are compared together. More than 128 records for one identifier are reported as ambiguous to bound reconciliation work.

`non-10-prefix` and `old-style-id` are information only. ISO 26324:2022 allows DOI prefixes other than `10.`. The EMNLP 2026 and ACL 2026 figures are context, not a score; the tool prints no verdict about a person. Three entries with at least half their author family names missing from matched records trigger the reported EMNLP criterion (b).

Exit codes: 0 means no findings (information may still appear); 1 means findings; 2 means invalid input or usage. The synthetic samples contain made-up titles, authors, and identifiers. Their DOIs use the handbook example prefix `10.1000` and their arXiv-shaped IDs are for papers that do not exist. The tool was written from the Goal's plain statement of the rules, with no code copied from HalluCiteChecker or any BibTeX library.

## Contributing

Bug reports and rule ideas are welcome in [issues](https://github.com/bde-labs/bib-library-check/issues). Questions and usage notes go in [discussions](https://github.com/bde-labs/bib-library-check/discussions). Run `bash check` before you open a pull request; it runs the unit tests and the bundled samples.

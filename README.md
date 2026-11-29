# Bib library check

Compare a BibTeX file with a supplied CSL-JSON library offline. From this directory run:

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

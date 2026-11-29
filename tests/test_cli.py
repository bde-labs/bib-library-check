import io
from pathlib import Path
import unittest
from typing import List, Tuple

from bib_library_check.cli import main

ROOT = Path(__file__).resolve().parent.parent
BIB = b'@misc{a, title={x}}'
LIBRARY = b'[]'


class CliTests(unittest.TestCase):
    def run_cli(self, args: List[str], bib: bytes = BIB, library: bytes = LIBRARY, broken: str = '') -> Tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        def reader(path: str, size: int) -> bytes:
            if path == broken:
                raise OSError()
            return bib if path == 'bib' else library
        code = main(args, out, err, reader)
        return code, out.getvalue(), err.getvalue()

    def run_sample(self, name: str) -> Tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        def reader(path: str, size: int) -> bytes:
            return (ROOT / 'samples' / Path(path).name).read_bytes()[:size]
        code = main(['samples/' + name + '.bib', 'samples/library.json'], out, err, reader)
        return code, out.getvalue(), err.getvalue()

    def test_cli_clean_exit_0(self) -> None:
        self.assertEqual(self.run_sample('clean'), (0, 'summary: 0 findings, 0 info, 4 entries\n', ''))

    def test_cli_bad_exit_1(self) -> None:
        self.assertEqual(self.run_sample('bad'), (1, 'ghost1: placeholder-or-malformed-id: eprint 2305.XXXX: placeholder digits (three or more X)\nghost1: placeholder-or-malformed-id: author First Last: placeholder name\nghost1: not-in-library: no library record has this DOI, arXiv id or title\nbadmonth: placeholder-or-malformed-id: eprint 2313.01234: month is not 01 to 12\nbadmonth: not-in-library: no library record has this DOI, arXiv id or title\ndigits: placeholder-or-malformed-id: eprint 2403.123: number must have 5 digits from 1501\nversionzero: placeholder-or-malformed-id: eprint 2403.01234v0: version v0 is not allowed\nnodoi: placeholder-or-malformed-id: doi 10.1000lake: DOI has no "/"\nnodoi: not-in-library: no library record has this DOI, arXiv id or title\nemptysuffix: placeholder-or-malformed-id: doi 10.1000/: DOI has an empty suffix after "/"\nemptysuffix: not-in-library: no library record has this DOI, arXiv id or title\nspacedoi: placeholder-or-malformed-id: doi 10.1000/lake 2024: DOI has whitespace\nspacedoi: not-in-library: no library record has this DOI, arXiv id or title\noddprefix: info non-10-prefix: doi 11.2000/abc.1 does not start with 10.\noddprefix: not-in-library: no library record has this DOI, arXiv id or title\nhijack: identifier-mismatch: doi 10.1000/lake.2024.001 belongs to "Tidal Mixing in Small Lakes", but the entry title is "Quantum Gravity for Cats"\nauthors1: author-mismatch: 1 of 1 author family names are not in the library record\nauthors2: author-mismatch: 1 of 2 author family names are not in the library record\nauthors3: author-mismatch: 3 of 3 author family names are not in the library record\noldid: info old-style-id: eprint hep-th/9901001 is an old-style arXiv id\noldid: not-in-library: no library record has this DOI, arXiv id or title\nauthor-rule-b: 3 entries have 50% or more author family names missing from the library (EMNLP 2026 criterion (b))\nsummary: 20 findings, 2 info, 13 entries\n', ''))

    def test_cli_unsupported_exit_2(self) -> None:
        self.assertEqual(self.run_sample('unsupported'), (2, '', 'error: bib: unsupported-syntax: entry type @string\n'))

    def test_cli_no_arguments(self) -> None:
        self.assertEqual(self.run_cli([]), (2, "", "error: " + 'expected BIB and LIBRARY arguments' + "\n"))

    def test_cli_one_argument(self) -> None:
        self.assertEqual(self.run_cli(['bib']), (2, "", "error: " + 'expected BIB and LIBRARY arguments' + "\n"))

    def test_cli_three_arguments(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library', 'extra']), (2, "", "error: " + 'expected BIB and LIBRARY arguments' + "\n"))

    def test_cli_unknown_option(self) -> None:
        self.assertEqual(self.run_cli(['--x']), (2, "", "error: " + 'unknown option' + "\n"))

    def test_cli_dash_is_unknown_option(self) -> None:
        self.assertEqual(self.run_cli(['-']), (2, "", "error: " + 'unknown option' + "\n"))

    def test_cli_bib_unreadable(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], broken='bib'), (2, "", "error: " + 'bib: cannot read input' + "\n"))

    def test_cli_library_unreadable(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], broken='library'), (2, "", "error: " + 'library: cannot read input' + "\n"))

    def test_cli_bib_empty(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], bib=b''), (2, "", "error: " + 'bib: input is empty' + "\n"))

    def test_cli_library_not_utf8(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], library=b'\xff'), (2, "", "error: " + 'library: input is not valid UTF-8' + "\n"))

    def test_cli_library_too_large(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], library=b'x' * 1048577), (2, "", "error: " + 'library: input is too large' + "\n"))

    def test_cli_library_not_json(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], library=b'{not json'), (2, "", "error: " + 'library: library is not valid JSON' + "\n"))

    def test_cli_bib_no_entries(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], bib=b'just text'), (2, "", "error: " + 'bib: no entries found' + "\n"))

    def test_cli_bib_is_read_before_library(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], bib=b'', library=b''), (2, "", "error: " + 'bib: input is empty' + "\n"))

    def test_cli_error_does_not_echo_input(self) -> None:
        self.assertEqual(self.run_cli(['bib', 'library'], bib=b'@string{secretvalue}'), (2, "", "error: " + 'bib: unsupported-syntax: entry type @string' + "\n"))


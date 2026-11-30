import inspect
import os
from pathlib import Path
import unittest

from bib_library_check import cli
from bib_library_check.bibtex import show
from bib_library_check.check import Line, author_names
from bib_library_check.library import normalize, arxiv_from_url
from bib_library_check.load import InputError, read_source
from bib_library_check.report import render

ROOT = Path(__file__).resolve().parent.parent


class UtilityTests(unittest.TestCase):
    def test_author_split_respects_nested_braces(self) -> None:
        self.assertEqual(author_names('{Research and {Development and Design}} and Doe, Jane'),
                         ['{Research and {Development and Design}}', 'Doe, Jane'])

    def test_arxiv_url_checks_host_and_valid_url(self) -> None:
        self.assertEqual(arxiv_from_url('https://www.arxiv.org/abs/hep-th/9901001?x=1'), 'hep-th/9901001')
        self.assertEqual(arxiv_from_url('https://export.arxiv.org/abs/2403.01234'), '2403.01234')
        self.assertEqual(arxiv_from_url('https://arxiv.org/pdf/2403.01234v2.pdf?download=1'), '2403.01234v2')
        self.assertEqual(arxiv_from_url('https://arxiv.org/pdf/hep-th/9901001'), 'hep-th/9901001')
        self.assertEqual(arxiv_from_url('https://arxiv.org/abs/2403.01234.pdf'), '2403.01234.pdf')
        for value in ('https://notarxiv.org/abs/2403.01234', 'https://example.org/arxiv.org/abs/2403.01234',
                      'https://[invalid/abs/2403.01234', 'https://arxiv.org/abs/2403.01234 other'):
            self.assertIsNone(arxiv_from_url(value))

    def test_normalize_commands_then_braces(self) -> None:
        self.assertEqual(normalize('\\textit{Ab} C-d'), 'ab c d')

    def test_normalize_nfkc_and_casefold(self) -> None:
        self.assertEqual(normalize('\ufb01ne Stra\u00dfe'), 'fine strasse')

    def test_normalize_punctuation_runs_become_one_space(self) -> None:
        self.assertEqual(normalize('a -- b__c'), 'a b c')

    def test_normalize_empty(self) -> None:
        self.assertEqual(normalize(''), '')

    def test_show_short_unchanged(self) -> None:
        self.assertEqual(show('abc'), 'abc')
        self.assertEqual(show('x' * 40), 'x' * 40)

    def test_show_cuts_at_40_with_dots(self) -> None:
        self.assertEqual(show('x' * 41), 'x' * 40 + '...')

    def test_show_replaces_non_ascii_and_control(self) -> None:
        self.assertEqual(show('a\u00e9\tb'), 'a??b')

    def test_read_ok(self) -> None:
        self.assertEqual(read_source('p', lambda path, size: b'x = 1\n'), 'x = 1\n')

    def test_read_bom_removed(self) -> None:
        self.assertEqual(read_source('p', lambda path, size: b'\xef\xbb\xbfx = 1\n'), 'x = 1\n')

    def assert_read_error(self, data: bytes, message: str) -> None:
        with self.assertRaises(InputError) as caught:
            read_source('p', lambda path, size: data)
        self.assertEqual(str(caught.exception), message)

    def test_read_empty_raises(self) -> None:
        self.assert_read_error(b'', 'input is empty')

    def test_read_blank_raises_empty(self) -> None:
        self.assert_read_error(b'  \n', 'input is empty')

    def test_read_bom_only_raises_empty(self) -> None:
        self.assert_read_error(b'\xef\xbb\xbf', 'input is empty')

    def test_read_exactly_1048576_bytes_ok(self) -> None:
        self.assertEqual(read_source('p', lambda path, size: b'x' * 1048576), 'x' * 1048576)

    def test_read_1048577_bytes_raises(self) -> None:
        self.assert_read_error(b'x' * 1048577, 'input is too large')

    def test_read_not_utf8_raises(self) -> None:
        self.assert_read_error(b'\xff\xfe', 'input is not valid UTF-8')

    def test_read_oserror_raises(self) -> None:
        def fail(path: str, size: int) -> bytes:
            raise OSError()
        with self.assertRaises(InputError) as caught:
            read_source('p', fail)
        self.assertEqual(str(caught.exception), 'cannot read input')

    def test_read_asks_for_1048577_bytes(self) -> None:
        calls = []
        def reader(path: str, size: int) -> bytes:
            calls.append((path, size))
            return b'x'
        read_source('the-path', reader)
        self.assertEqual(calls, [('the-path', 1048577)])

    def test_render_clean(self) -> None:
        self.assertEqual(render([], 2), ('summary: 0 findings, 0 info, 2 entries\n', 0))

    def test_render_info_does_not_change_exit(self) -> None:
        self.assertEqual(render([Line(True, 'old-style-id', 'k', 'd')], 1), ('k: info old-style-id: d\nsummary: 0 findings, 1 info, 1 entries\n', 0))

    def test_render_findings_then_summary(self) -> None:
        lines = [Line(False, 'not-in-library', 'k', 'd'), Line(True, 'old-style-id', 'k', 'd'), Line(False, 'author-rule-b', '', 'd')]
        self.assertEqual(render(lines, 1), ('k: not-in-library: d\nk: info old-style-id: d\nauthor-rule-b: d\nsummary: 2 findings, 1 info, 1 entries\n', 1))

    def test_cli_module_runs_as_main(self) -> None:
        self.assertIn('if __name__ == "__main__":', inspect.getsource(cli))

    def test_check_script_is_executable(self) -> None:
        self.assertTrue(os.access(ROOT / 'check', os.X_OK))

    def test_code_has_no_forbidden_calls(self) -> None:
        for path in (ROOT / 'bib_library_check').glob('*.py'):
            source = path.read_text(encoding='utf-8')
            for forbidden in ('os.environ', 'os.getenv', 'import os', 'subprocess', 'importlib', 'eval(', 'exec(', 'socket', 'urllib', 'tempfile', 'splitlines'):
                self.assertNotIn(forbidden, source, str(path))

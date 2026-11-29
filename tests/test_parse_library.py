import unittest

from bib_library_check.bibtex import parse_bib
from bib_library_check.cli import check_texts
from bib_library_check.load import InputError


class ParseCases(unittest.TestCase):
    def test_parse_brace_quote_and_number_values(self) -> None:
        self.assertEqual(parse_bib('@article{k1, title={A}, journal="B", year=2024}'), [('k1', 'article', {'title': 'A', 'journal': 'B', 'year': '2024'})])

    def test_parse_nested_braces_kept_in_value(self) -> None:
        self.assertEqual(parse_bib('@misc{k, title={A {B} C}}'), [('k', 'misc', {'title': 'A {B} C'})])

    def test_parse_braces_inside_quoted_value(self) -> None:
        self.assertEqual(parse_bib('@misc{k, title="A {\\"} B"}'), [('k', 'misc', {'title': 'A {\\"} B'})])

    def test_parse_text_between_entries_ignored(self) -> None:
        self.assertEqual(parse_bib('notes here\n@misc{a, title={X}}\nmore notes\n@misc{b, title={Y}}\n'), [('a', 'misc', {'title': 'X'}), ('b', 'misc', {'title': 'Y'})])

    def test_parse_duplicate_field_first_wins(self) -> None:
        self.assertEqual(parse_bib('@misc{k, title={One}, title={Two}}'), [('k', 'misc', {'title': 'One'})])

    def test_parse_names_and_types_case_insensitive(self) -> None:
        self.assertEqual(parse_bib('@ARTICLE{K, Title={A}, DOI={d}}'), [('K', 'article', {'title': 'A', 'doi': 'd'})])

    def test_parse_whitespace_collapsed_and_trimmed(self) -> None:
        self.assertEqual(parse_bib('@misc{k, title={  A \n  B   }}'), [('k', 'misc', {'title': 'A B'})])

    def test_parse_trailing_comma_ok(self) -> None:
        self.assertEqual(parse_bib('@misc{k, title={A},}'), [('k', 'misc', {'title': 'A'})])

    def test_parse_entry_without_fields_ok(self) -> None:
        self.assertEqual(parse_bib('@misc{k,}'), [('k', 'misc', {})])

    def test_parse_parentheses_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ parentheses\\ around\\ an\\ entry\\Z'):
            parse_bib('@article(k, title={A})')

    def test_parse_string_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ entry\\ type\\ @string\\Z'):
            parse_bib('@string{a = "b"}')

    def test_parse_preamble_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ entry\\ type\\ @preamble\\Z'):
            parse_bib('@preamble{x}')

    def test_parse_comment_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ entry\\ type\\ @comment\\Z'):
            parse_bib('@comment{x}')

    def test_parse_unknown_type_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ entry\\ type\\ @thing\\Z'):
            parse_bib('@thing{k, title={A}}')

    def test_parse_concatenation_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ \\#\\ concatenation\\Z'):
            parse_bib('@misc{k, title={A} # {B}}')

    def test_parse_macro_value_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ macro\\ value\\Z'):
            parse_bib('@misc{k, title=acm}')

    def test_parse_unbalanced_braces_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ unbalanced\\ braces\\Z'):
            parse_bib('@misc{k, title={A {B}')

    def test_parse_unterminated_string_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ unterminated\\ string\\Z'):
            parse_bib('@misc{k, title="abc')

    def test_parse_missing_comma_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ expected\\ ,\\ or\\ \\}\\Z'):
            parse_bib('@misc{k, title={A} year={B}}')

    def test_parse_missing_key_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ bad\\ entry\\Z'):
            parse_bib('@misc{, title={A}}')

    def test_parse_bad_field_unsupported(self) -> None:
        with self.assertRaisesRegex(InputError, '^unsupported\\-syntax:\\ bad\\ field\\Z'):
            parse_bib('@misc{k, =x}')

    def test_parse_no_entries(self) -> None:
        with self.assertRaisesRegex(InputError, '^no\\ entries\\ found\\Z'):
            parse_bib('just words, no entries')


class LibraryCases(unittest.TestCase):
    def test_library_not_json(self) -> None:
        with self.assertRaisesRegex(InputError, '^library:\\ library\\ is\\ not\\ valid\\ JSON\\Z'):
            check_texts("@misc{a, title={x}}", '{oops')

    def test_library_not_a_list(self) -> None:
        with self.assertRaisesRegex(InputError, '^library:\\ library\\ is\\ not\\ a\\ JSON\\ list\\Z'):
            check_texts("@misc{a, title={x}}", '{"title": "A"}')

    def test_library_item_not_an_object(self) -> None:
        with self.assertRaisesRegex(InputError, '^library:\\ library\\ item\\ is\\ not\\ an\\ object\\Z'):
            check_texts("@misc{a, title={x}}", '["A"]')

    def test_library_title_wrong_type(self) -> None:
        with self.assertRaisesRegex(InputError, '^library:\\ library\\ item\\ has\\ a\\ wrong\\ field\\ type\\Z'):
            check_texts("@misc{a, title={x}}", '[{"title": 5}]')

    def test_library_author_wrong_type(self) -> None:
        with self.assertRaisesRegex(InputError, '^library:\\ library\\ item\\ has\\ a\\ wrong\\ field\\ type\\Z'):
            check_texts("@misc{a, title={x}}", '[{"title": "A", "author": "Ng"}]')

    def test_library_author_item_wrong_type(self) -> None:
        with self.assertRaisesRegex(InputError, '^library:\\ library\\ item\\ has\\ a\\ wrong\\ field\\ type\\Z'):
            check_texts("@misc{a, title={x}}", '[{"title": "A", "author": ["Ng"]}]')


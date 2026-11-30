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

    def test_inter_entry_email_and_at_signs_are_ignored(self) -> None:
        text = 'contact foo\x40example.com\n@misc{a,}\n% other\x40sample.invalid and @ sign\n@misc{b,}'
        self.assertEqual([entry.key for entry in parse_bib(text)], ['a', 'b'])

    def test_unsupported_entry_after_email_is_still_rejected(self) -> None:
        with self.assertRaisesRegex(InputError, 'entry type @string'):
            parse_bib('@misc{a,}\nfoo\x40example.com\n@string{x}')

    def test_adjacent_text_does_not_hide_entry(self) -> None:
        self.assertEqual([e.key for e in parse_bib('@misc{a,}notes@misc{b,}')], ['a', 'b'])

    def test_malformed_supported_header_is_rejected(self) -> None:
        with self.assertRaisesRegex(InputError, 'bad entry'):
            parse_bib('@misc{a,}\n@article broken')

    def test_comment_entry_like_text_is_ignored(self) -> None:
        self.assertEqual([e.key for e in parse_bib('% ignore @string{x}\n@misc{a,}')], ['a'])

    def test_inline_percent_comments_skip_entry_syntax(self) -> None:
        self.assertEqual([e.key for e in parse_bib('@misc{a,} notes % @string{x}\n@misc{b,}')], ['a', 'b'])
        self.assertEqual([e.key for e in parse_bib('@misc{a,} notes % @misc{b,}')], ['a'])

    def test_escaped_percent_does_not_start_comment(self) -> None:
        self.assertEqual([e.key for e in parse_bib(r'@misc{a,} 100\% @misc{b,}')], ['a', 'b'])
        self.assertEqual([e.key for e in parse_bib(r'@misc{a,} 100\\% @misc{b,}')], ['a'])

    def test_email_with_entry_type_domain_is_ignored(self) -> None:
        self.assertEqual([e.key for e in parse_bib('user\x40article-lab.invalid user@article @misc{a,}')], ['a'])

    def test_email_adjacent_entry_and_comment(self) -> None:
        text = 'user@article@misc{a,}\nuser@article\n% ignore @string{x}\n@misc{b,}'
        self.assertEqual([e.key for e in parse_bib(text)], ['a', 'b'])

    def test_comments_between_fields_and_values(self) -> None:
        text = '@misc% header\n{a% key\n, title % field\n= % value\n{100% literal}, % next\n doi={10.1/x}% end\n}'
        self.assertEqual(parse_bib(text)[0].fields, {'title': '100% literal', 'doi': '10.1/x'})
        self.assertEqual(parse_bib('@misc{x, title="literal % text"}')[0].fields['title'], 'literal % text')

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


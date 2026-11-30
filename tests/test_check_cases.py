import unittest

from bib_library_check.cli import check_texts

LIBRARY = '[\n {\n  "title": "Alpha Study of Rivers",\n  "DOI": "10.1000/alpha.1",\n  "author": [\n   {\n    "family": "Ng",\n    "given": "A"\n   },\n   {\n    "family": "Berg",\n    "given": "B"\n   }\n  ]\n },\n {\n  "title": "Beta Notes on Lakes",\n  "URL": "https://arxiv.org/abs/2403.01234v2",\n  "author": [\n   {\n    "family": "Cole",\n    "given": "C"\n   }\n  ]\n },\n {\n  "title": "Gamma Survey of Seas",\n  "DOI": "10.48550/arXiv.2209.04567",\n  "author": [\n   {\n    "literal": "Sea Group"\n   }\n  ]\n },\n {\n  "title": "Delta Atlas",\n  "author": [\n   {\n    "family": "Dos Santos",\n    "given": "D"\n   }\n  ]\n }\n]\n'


class CheckCases(unittest.TestCase):
    def test_duplicate_title_conflicts_are_order_independent(self) -> None:
        import json
        a = {'title': 'Alpha', 'author': [{'family': 'Ng'}]}
        b = {'title': 'Alpha', 'author': [{'family': 'Cole'}]}
        for records in ([a, b], [b, a]):
            output, code = check_texts('@misc{a, title={Alpha}, author={A Ng}}', json.dumps(records))
            self.assertEqual(code, 1)
            self.assertIn('identifier-ambiguous', output)
            self.assertNotIn('author-mismatch', output)

    def test_duplicate_title_with_missing_authors_is_ambiguous(self) -> None:
        import json
        records = [{'title': 'Alpha'}, {'title': 'Alpha', 'author': [{'family': 'Cole'}]}]
        for order in (records, list(reversed(records))):
            output, code = check_texts('@misc{a, title={Alpha}, author={A Ng}}', json.dumps(order))
            self.assertEqual(code, 1)
            self.assertIn('identifier-ambiguous', output)
            self.assertNotIn('author-mismatch', output)

    def test_duplicate_title_compatible_records_and_bound(self) -> None:
        import json
        record = {'title': 'Alpha', 'author': [{'family': 'Ng'}]}
        bib = '@misc{a, title={Alpha}, author={A Ng}}'
        self.assertEqual(check_texts(bib, json.dumps([record, record])), ('summary: 0 findings, 0 info, 1 entries\n', 0))
        output, code = check_texts(bib, json.dumps([record] * 129))
        self.assertEqual(code, 1)
        self.assertIn('too many library records', output)

    def test_historic_subject_alias_matches_canonical_arxiv_id(self) -> None:
        import json
        for entry_id, library_id in [('physics.acc-ph/9911027v2', 'physics/9911027'),
                                     ('physics/9911027', 'physics.acc-ph/9911027')]:
            bib = '@misc{a, title={Alpha}, eprint={' + entry_id + '}}'
            library = json.dumps([{'title': 'Alpha', 'URL': 'https://arxiv.org/abs/' + library_id}])
            output, code = check_texts(bib, library)
            self.assertEqual(code, 0, output)
            self.assertNotIn('not-in-library', output)
            self.assertNotIn('malformed', output)

    def test_historic_alias_in_uppercase_doi_matches_canonical_id(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.48550/ARXIV.PHYSICS.ACC-PH/9911027"}]'
        output, code = check_texts('@misc{a, title={Alpha}, eprint={physics/9911027}}', library)
        self.assertEqual(code, 0, output)
        self.assertNotIn('not-in-library', output)

    def test_all_supported_lowercase_historic_classes_match_canonical_ids(self) -> None:
        import json
        from bib_library_check.bibtex import Entry
        from bib_library_check.check import id_problem, match_record
        from bib_library_check.library import LEGACY_SUBJECT_CLASSES, load_library
        for archive, classes in LEGACY_SUBJECT_CLASSES.items():
            for category in classes:
                with self.subTest(archive=archive, category=category):
                    alias = archive + '.' + category + '/9911027'
                    canonical = archive + '/9911027'
                    self.assertIsNone(id_problem(alias + 'v2'))
                    for source, target in ((alias, canonical), (canonical, alias)):
                        records = load_library(json.dumps([{'URL': 'https://arxiv.org/abs/' + target}]))
                        candidates, via = match_record(Entry('a', 'misc', {'eprint': source}), records)
                        self.assertEqual(len(candidates), 1)
                        self.assertIsNotNone(via)

    def test_unrecognized_historic_class_does_not_match(self) -> None:
        library = '[{"title":"Alpha", "URL":"https://arxiv.org/abs/hep-th/9911027"}]'
        output, code = check_texts('@misc{a, title={Alpha}, eprint={hep-th.not-real/9911027}}', library)
        self.assertEqual(code, 1)
        self.assertIn('placeholder-or-malformed-id', output)

    def test_doi_enclosing_groups_match_without_losing_internal_braces(self) -> None:
        from bib_library_check.library import clean_doi
        library = '[{"title":"Alpha", "DOI":"10.1000/x"}]'
        for value in ('{10.1000/x}', '{{10.1000/x}}', '{ { 10.1000/x } }'):
            output, code = check_texts('@misc{x, title={Alpha}, doi={' + value + '}}', library)
            self.assertEqual(code, 0, output)
            self.assertNotIn('non-10-prefix', output)
        self.assertEqual(clean_doi('{10.1000/{x}}'), '10.1000/{x}')
        self.assertEqual(clean_doi('{10.1000/x}{oops}'), '{10.1000/x}{oops}')
        self.assertEqual(clean_doi('{' * 20000 + '10.1000/x' + '}' * 20000), '10.1000/x')

    def test_analyze_indexes_library_once_for_many_entries(self) -> None:
        from bib_library_check.bibtex import Entry
        from bib_library_check.check import analyze
        from bib_library_check.library import load_library
        import json
        class Counted(list):
            iterations = 0
            def __iter__(self):
                self.iterations += 1
                return super().__iter__()
        records = Counted(load_library(json.dumps([{'title': 'Title %d' % i} for i in range(1000)])))
        entries = [Entry('e%d' % i, 'misc', {'title': 'Title %d' % i}) for i in range(1000)]
        self.assertEqual(analyze(entries, records), [])
        self.assertEqual(records.iterations, 1)

    def test_large_secondary_identifier_match_fails_closed(self) -> None:
        import json
        records = [{'title': 'Alpha', 'DOI': '10.1000/alpha'}]
        records += [{'title': 'Beta', 'URL': 'https://arxiv.org/abs/2403.01234'}] * 129
        output, code = check_texts('@misc{a, title={Alpha}, doi={10.1000/alpha}, eprint={2403.01234}}', json.dumps(records))
        self.assertEqual(code, 1)
        self.assertIn('identifier-ambiguous', output)

    def test_unknown_legacy_archive_is_malformed_even_with_matching_title(self) -> None:
        output, code = check_texts('@misc{a, title={Alpha}, eprint={made-up/9912001}}', '[{"title":"Alpha"}]')
        self.assertEqual(code, 1)
        self.assertIn('placeholder-or-malformed-id', output)
        self.assertNotIn('info old-style-id', output)

    def test_actual_old_archives_and_invalid_archive_classes(self) -> None:
        from bib_library_check.check import id_problem
        for archive in ('hep-th', 'math', 'cs', 'nlin', 'q-bio', 'acc-phys', 'alg-geom', 'bayes-an', 'supr-con'):
            with self.subTest(archive=archive):
                self.assertIsNone(id_problem(archive + '/9912001'))
        for archive in ('made-up', 'astro-fake', 'q-fin', 'hep-th.GT'):
            with self.subTest(archive=archive):
                self.assertIsNotNone(id_problem(archive + '/9912001'))
        self.assertIsNone(id_problem('math.GT/0309136'))
        self.assertIsNone(id_problem('math.LA/9901001'))
        self.assertIsNotNone(id_problem('math.ZZ/0309136'))

    def test_historical_classes_match_canonical_pdf_and_eprint(self) -> None:
        import json
        for archive, subject in (('math', 'GT'), ('math', 'LA'), ('cs', 'AR'), ('nlin', 'AO'), ('q-bio', 'BM')):
            identifier = archive + '/0309136'
            alias = archive + '.' + subject + '/0309136'
            bib = '@misc{a, eprint={' + alias + '}, url={https://arxiv.org/pdf/' + identifier + '.pdf}}'
            output, code = check_texts(bib, json.dumps([{'URL': 'https://arxiv.org/abs/' + alias}]))
            self.assertEqual(code, 0, output)
            self.assertNotIn('identifier-mismatch', output)

    def test_library_pdf_urls_match_eprints(self) -> None:
        import json
        for identifier, url in (('2403.01234', 'https://arxiv.org/pdf/2403.01234.pdf'),
                                ('2403.01234', 'https://export.arxiv.org/pdf/2403.01234v2?download=1'),
                                ('hep-th/9901001', 'https://www.arxiv.org/pdf/hep-th/9901001v2.pdf')):
            with self.subTest(url=url):
                output, code = check_texts('@misc{a, eprint={' + identifier + '}}', json.dumps([{'URL': url}]))
                self.assertEqual(code, 0, output)
                self.assertNotIn('not-in-library', output)

    def test_legacy_arxiv_doi_emits_old_style_information(self) -> None:
        library = '[{"title":"Alpha"}]'
        for doi in ('10.48550/arXiv.hep-th/9901001', 'https://doi.org/10.48550/arXiv.math.GT/0309136v2'):
            with self.subTest(doi=doi):
                output, code = check_texts('@misc{a, title={Alpha}, doi={' + doi + '}}', library)
                self.assertEqual(code, 0, output)
                self.assertIn('info old-style-id: doi ', output)
                self.assertIn('summary: 0 findings, 1 info', output)
        for doi in ('10.48550/arXiv.2403.01234', '10.1000/example'):
            output, code = check_texts('@misc{a, title={Alpha}, doi={' + doi + '}}', library)
            self.assertEqual(code, 0, output)
            self.assertNotIn('old-style-id', output)
        output, code = check_texts('@misc{a, title={Alpha}, doi={10.48550/arXiv.hep-th/9001001}}', library)
        self.assertEqual(code, 1)
        self.assertIn('placeholder-or-malformed-id', output)
        self.assertNotIn('old-style-id', output)

    def test_tex_accented_families_match_unicode(self) -> None:
        import json
        cases = [(r'G{\"o}del', 'Gödel'), (r"Garc{\'i}a", 'García'),
                 (r'{\v{S}}imek', 'Šimek'), (r'Fran{\c{c}}ois', 'François'),
                 (r'{\L}ukasiewicz', 'Łukasiewicz'), (r'S{\o}rensen', 'Sørensen'),
                 (r'M{\"u}ller', 'Müller')]
        for tex, family in cases:
            with self.subTest(tex=tex):
                bib = '@misc{a, title={Alpha}, author={Kurt ' + tex + '}}'
                output, code = check_texts(bib, json.dumps([{'title': 'Alpha', 'author': [{'family': family}]}]))
                self.assertEqual(code, 0, output)
                self.assertNotIn('author-mismatch', output)
        for name in (r'S\o rensen, Kurt', r'Kurt S\o rensen'):
            output, code = check_texts('@misc{a, title={Alpha}, author={' + name + '}}',
                                       json.dumps([{'title': 'Alpha', 'author': [{'family': 'Sørensen'}]}]))
            self.assertEqual(code, 0, output)
        output, code = check_texts(r'@misc{a, title={Alpha}, author={Kurt G{\"o}del}}',
                                   json.dumps([{'title': 'Alpha', 'author': [{'family': 'Godel'}]}]))
        self.assertEqual(code, 1)
        self.assertIn('author-mismatch', output)

    def test_shared_doi_is_reported_without_order_dependent_mismatches(self) -> None:
        import json
        alpha = {'title': 'Alpha', 'DOI': '10.1000/shared', 'author': [{'family': 'Ng'}]}
        beta = {'title': 'Beta', 'DOI': '10.1000/shared', 'author': [{'family': 'Cole'}]}
        bib = '@misc{a, title={Beta}, author={C Cole}, doi={10.1000/shared}}'
        for records in ([alpha, beta], [beta, alpha]):
            with self.subTest(first=records[0]['title']):
                output, code = check_texts(bib, json.dumps(records))
                self.assertEqual(code, 1)
                self.assertIn('identifier-ambiguous', output)
                self.assertNotIn('author-mismatch', output)
                self.assertNotIn('belongs to', output)

    def test_duplicate_shared_doi_records_with_same_metadata_are_accepted(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Ng"}]}, {"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Ng"}]}]'
        bib = '@misc{a, title={Alpha}, doi={10.1000/shared}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_shared_arxiv_with_distinct_records_is_ambiguous(self) -> None:
        library = '[{"title":"Alpha", "URL":"https://arxiv.org/abs/2403.01234", "author":[{"family":"Ng"}]}, {"title":"Beta", "URL":"https://arxiv.org/abs/2403.01234", "author":[{"family":"Cole"}]}]'
        output, code = check_texts('@misc{a, title={Beta}, eprint={2403.01234}}', library)
        self.assertEqual(code, 1)
        self.assertIn('identifier-ambiguous', output)

    def test_shared_doi_same_title_different_authors_is_ambiguous(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Ng"}]}, {"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Cole"}]}]'
        output, code = check_texts('@misc{a, title={Alpha}, doi={10.1000/shared}}', library)
        self.assertEqual(code, 1)
        self.assertIn('identifier-ambiguous', output)

    def test_shared_doi_prefers_nonempty_author_metadata_in_either_order(self) -> None:
        import json
        sparse = {'title': 'Alpha', 'DOI': '10.1000/shared'}
        rich = {'title': 'Alpha', 'DOI': '10.1000/shared', 'author': [{'family': 'Ng'}]}
        bib = '@misc{a, title={Alpha}, author={A Ng}, doi={10.1000/shared}}'
        for records in ([sparse, rich], [rich, sparse]):
            self.assertEqual(check_texts(bib, json.dumps(records)), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_shared_doi_combines_complementary_metadata(self) -> None:
        import json
        title = {'title': 'Alpha', 'DOI': '10.1000/shared'}
        author = {'DOI': '10.1000/shared', 'author': [{'family': 'Ng'}]}
        bib = '@misc{a, title={Alpha}, author={A Ng}, doi={10.1000/shared}}'
        for records in ([title, author], [author, title]):
            self.assertEqual(check_texts(bib, json.dumps(records)), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_shared_doi_allows_equivalent_omitted_particle(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Neumann"}]}, {"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"von Neumann"}]}]'
        self.assertEqual(check_texts('@misc{a, title={Alpha}, author={John von Neumann}, doi={10.1000/shared}}', library),
                         ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_shared_doi_does_not_treat_arbitrary_surname_prefix_as_particle(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Smith"}]}, {"title":"Alpha", "DOI":"10.1000/shared", "author":[{"family":"Brown Smith"}]}]'
        output, code = check_texts('@misc{a, title={Alpha}, doi={10.1000/shared}}', library)
        self.assertEqual(code, 1)
        self.assertIn('identifier-ambiguous', output)

    def test_many_shared_identifier_records_are_bounded_and_ambiguous(self) -> None:
        import json
        library = json.dumps([{'title': 'Alpha', 'DOI': '10.1000/shared'}] * 129)
        output, code = check_texts('@misc{a, title={Alpha}, doi={10.1000/shared}}', library)
        self.assertEqual(code, 1)
        self.assertIn('too many library records to reconcile', output)

    def test_doi_and_arxiv_matching_different_records_are_reported(self) -> None:
        for field in ('eprint={2403.01234}', 'url={https://arxiv.org/abs/2403.01234v2}'):
            with self.subTest(field=field):
                bib = '@misc{a, title={Alpha Study of Rivers}, doi={10.1000/alpha.1}, ' + field + '}'
                output, code = check_texts(bib, LIBRARY)
                self.assertEqual(code, 1)
                self.assertIn('identifier-mismatch', output)
                self.assertIn('match different library records', output)

    def test_consistent_doi_and_arxiv_identifiers_match(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/alpha", "URL":"https://arxiv.org/abs/2403.01234"}]'
        bib = '@misc{a, title={Alpha}, doi={10.1000/alpha}, eprint={2403.01234v2}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_secondary_identifier_conflicting_records_are_ambiguous(self) -> None:
        import json
        shared = {'title': 'Alpha', 'DOI': '10.1000/a', 'URL': 'https://arxiv.org/abs/2403.01234', 'author': [{'family': 'Ng'}]}
        for other in ({'title': 'Beta', 'URL': 'https://arxiv.org/abs/2403.01234', 'author': [{'family': 'Ng'}]},
                      {'title': 'Alpha', 'URL': 'https://arxiv.org/abs/2403.01234', 'author': [{'family': 'Cole'}]}):
            for records in ([shared, other], [other, shared]):
                with self.subTest(other=other, first=records[0]):
                    output, code = check_texts('@misc{a, title={Alpha}, doi={10.1000/a}, eprint={2403.01234}}', json.dumps(records))
                    self.assertEqual(code, 1)
                    self.assertIn('identifier-ambiguous', output)
                    self.assertNotIn('author-mismatch', output)

    def test_identifier_sets_with_a_shared_record_are_not_conflicts(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/alpha", "URL":"https://arxiv.org/abs/2403.01234"}, {"title":"Alpha", "DOI":"10.1000/alpha"}]'
        bib = '@misc{a, title={Alpha}, doi={10.1000/alpha}, eprint={2403.01234}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_identifiers_in_duplicate_records_with_same_title_and_authors(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/alpha", "author":[{"family":"Ng"}]}, {"title":"Alpha", "URL":"https://arxiv.org/abs/2403.01234", "author":[{"family":"Ng"}]}]'
        bib = '@misc{a, title={Alpha}, doi={10.1000/alpha}, eprint={2403.01234}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_duplicate_records_with_equivalent_particle_forms(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.1000/alpha", "author":[{"family":"von Neumann"}]}, {"title":"Alpha", "URL":"https://arxiv.org/abs/2403.01234", "author":[{"family":"Neumann", "non-dropping-particle":"von"}]}]'
        bib = '@misc{a, title={Alpha}, doi={10.1000/alpha}, eprint={2403.01234}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_identifiers_in_records_without_enough_metadata_are_ambiguous(self) -> None:
        library = '[{"DOI":"10.1000/alpha"}, {"URL":"https://arxiv.org/abs/2403.01234"}]'
        bib = '@misc{a, title={Alpha}, doi={10.1000/alpha}, eprint={2403.01234}}'
        output, code = check_texts(bib, library)
        self.assertEqual(code, 1)
        self.assertIn('identifier-ambiguous', output)
        self.assertNotIn('identifier-mismatch', output)

    def test_distinct_arxiv_identifiers_on_same_record_are_conflicting(self) -> None:
        library = '[{"title":"Alpha", "DOI":"10.48550/arxiv.2403.01234", "URL":"https://arxiv.org/abs/2209.04567", "author":[{"family":"Ng"}]}]'
        bib = '@misc{a, title={Alpha}, doi={10.48550/arxiv.2403.01234}, url={https://arxiv.org/abs/2209.04567}}'
        output, code = check_texts(bib, library)
        self.assertEqual(code, 1)
        self.assertIn('entry supplies different arXiv identifiers', output)

    def test_legacy_date_cutoff_preserves_real_july_1991_id(self) -> None:
        from bib_library_check.check import id_problem
        for value in ('hep-th/9001001', 'hep-th/9106001'):
            self.assertEqual(id_problem(value), 'old-style arXiv ids start at 9107')
        # arxiv.org/abs/hep-lat/9107001 is a real record, despite its date.
        self.assertIsNone(id_problem('hep-lat/9107001'))
        self.assertIsNone(id_problem('hep-th/9108001'))
        self.assertIsNone(id_problem('hep-th/0703001'))
        self.assertEqual(id_problem('hep-th/0704001'), 'old-style arXiv ids end at 0703')

    def test_doi_label_allows_surrounding_whitespace_only(self) -> None:
        for doi in ('doi: 10.1000/alpha.1', 'DOI:  10.1000/alpha.1  '):
            with self.subTest(doi=doi):
                self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, doi={' + doi + '}}', LIBRARY),
                                 ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_old_arxiv_ids_stop_at_march_2007(self) -> None:
        for ident, invalid in [('hep-th/0703001', False), ('hep-th/0704001', True), ('hep-th/0801001', True), ('hep-th/9912001', False)]:
            with self.subTest(ident=ident):
                output, code = check_texts('@misc{a, title={Delta Atlas}, eprint={' + ident + '}}', LIBRARY)
                self.assertEqual('old-style arXiv ids end at 0703' in output, invalid)
                self.assertEqual(code, 1 if invalid else 0)
    def test_author_lowercase_family_particles(self) -> None:
        library = '[{"title":"Test Work", "author":[{"family":"von Neumann"}]}]'
        self.assertEqual(check_texts('@misc{a, title={Test Work}, author={John von Neumann}}', library),
                         ('summary: 0 findings, 0 info, 1 entries\n', 0))
        split = '[{"title":"Test Work", "author":[{"family":"Neumann", "non-dropping-particle":"von"}]}]'
        self.assertEqual(check_texts('@misc{a, title={Test Work}, author={John von Neumann}}', split),
                         ('summary: 0 findings, 0 info, 1 entries\n', 0))
        omitted = '[{"title":"Test Work", "author":[{"family":"Neumann"}]}]'
        self.assertEqual(check_texts('@misc{a, title={Test Work}, author={John von Neumann}}', omitted),
                         ('summary: 0 findings, 0 info, 1 entries\n', 0))
        self.assertEqual(check_texts('@misc{a, title={Test Work}, author={John {von} Neumann}}', omitted),
                         ('summary: 0 findings, 0 info, 1 entries\n', 0))
        self.assertEqual(check_texts(r'@misc{a, title={Test Work}, author={John {\v{v}an} Neumann}}', omitted),
                         ('summary: 0 findings, 0 info, 1 entries\n', 0))
        output, status = check_texts('@misc{a, title={Test Work}, author={John van Neumann}}', split)
        self.assertEqual(status, 1)
        self.assertIn('author-mismatch', output)

    def test_corporate_name_never_uses_particle_fallback(self) -> None:
        library = '[{"title":"Test Work", "author":[{"literal":"Group"}]}]'
        output, status = check_texts('@misc{a, title={Test Work}, author={{research and Development Group}}}', library)
        self.assertEqual(status, 1)
        self.assertIn('author-mismatch', output)

    def test_latex_command_in_given_name_is_not_a_particle(self) -> None:
        library = '[{"title":"Test Work", "author":[{"family":"Smith"}]}]'
        for name in (r'{\v S}imon Smith', r'{\AA}se Smith'):
            self.assertEqual(check_texts('@misc{a, title={Test Work}, author={' + name + '}}', library),
                             ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_control_in_entry_key_is_not_rendered(self) -> None:
        output, status = check_texts('@misc{\x1b[2Jkey, title={Unknown Paper}}', LIBRARY)
        self.assertEqual(status, 1)
        self.assertNotIn('\x1b', output)
        self.assertIn('?[2Jkey', output)

    def test_braced_corporate_author_with_and_matches_literal(self) -> None:
        library = '[{"title":"Research Work", "author":[{"literal":"Research and Development Group"}]}]'
        bib = '@misc{a, title={Research Work}, author={{Research and Development Group}}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))
        bib = '@misc{a, title={Research Work}, author={{Research and {Development} Group}}}'
        self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_unrelated_urls_cannot_match_arxiv_identifiers(self) -> None:
        for url in ('https://notarxiv.org/abs/2403.01234',
                    'https://example.org/arxiv.org/abs/2403.01234'):
            bib = '@misc{a, title={Wrong Title}, url={' + url + '}}'
            output, code = check_texts(bib, LIBRARY)
            self.assertEqual(code, 1)
            self.assertIn('not-in-library', output)
            self.assertNotIn('identifier-mismatch', output)

    def test_very_long_arxiv_versions_do_not_crash(self) -> None:
        for digits, invalid in [('0' * 5000, True), ('1' * 5000, False)]:
            bib = '@misc{a, title={Beta Notes on Lakes}, eprint={2403.01234v' + digits + '}}'
            output, code = check_texts(bib, LIBRARY)
            self.assertEqual('version v0 is not allowed' in output, invalid)
            self.assertEqual(code, 1 if invalid else 0)

    def test_check_clean_by_doi_ascii_case_insensitive(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, doi={10.1000/ALPHA.1}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_clean_by_doi_url_form(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, doi={https://doi.org/10.1000/alpha.1}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_identifier_match_without_library_title(self) -> None:
        library = '[{"DOI":"10.1000/alpha.1"},{"URL":"https://arxiv.org/abs/2403.01234"}]'
        for bib in ('@misc{a, title={Some Title}, doi={10.1000/alpha.1}}',
                    '@misc{a, title={Some Title}, eprint={2403.01234}}'):
            with self.subTest(bib=bib):
                self.assertEqual(check_texts(bib, library), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_doi_empty_prefix_is_invalid(self) -> None:
        output, code = check_texts('@misc{a, title={Delta Atlas}, doi={/article}}', LIBRARY)
        self.assertEqual(code, 1)
        self.assertIn('empty prefix', output)
        self.assertNotIn('info non-10-prefix', output)

    def test_check_clean_by_arxiv_id_version_stripped(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Beta Notes on Lakes}, eprint={2403.01234v1}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_clean_by_arxiv_prefix_removed(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Beta Notes on Lakes}, eprint={arXiv:2403.01234}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_clean_by_arxiv_doi(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Gamma Survey of Seas}, doi={10.48550/arXiv.2209.04567}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_clean_by_arxiv_abs_url(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Beta Notes on Lakes}, url={https://arxiv.org/abs/2403.01234}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_clean_by_title_only(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={{Delta} atlas}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_title_normalization_commands_nfkc_case_punctuation(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={\\textit{DELTA}   Atlas!}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_title_match_when_identifiers_match_nothing(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/unknown}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_not_in_library(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Something Else}}', LIBRARY), ('a: not-in-library: no library record has this DOI, arXiv id or title\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_not_in_library_without_title(self) -> None:
        self.assertEqual(check_texts('@misc{a, year={2024}}', LIBRARY), ('a: not-in-library: no library record has this DOI, arXiv id or title\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_identifier_mismatch_doi(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Quantum Gravity for Cats}, doi={10.1000/alpha.1}}', LIBRARY), ('a: identifier-mismatch: doi 10.1000/alpha.1 belongs to "Alpha Study of Rivers", but the entry title is "Quantum Gravity for Cats"\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_identifier_mismatch_arxiv(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Quantum Gravity for Cats}, eprint={2403.01234}}', LIBRARY), ('a: identifier-mismatch: arXiv id 2403.01234 belongs to "Beta Notes on Lakes", but the entry title is "Quantum Gravity for Cats"\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_identifier_mismatch_entry_without_title(self) -> None:
        self.assertEqual(check_texts('@misc{a, doi={10.1000/alpha.1}}', LIBRARY), ('a: identifier-mismatch: doi 10.1000/alpha.1 belongs to "Alpha Study of Rivers", but the entry title is ""\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_doi_match_wins_over_title_of_another_record(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/alpha.1}}', LIBRARY), ('a: identifier-mismatch: doi 10.1000/alpha.1 belongs to "Alpha Study of Rivers", but the entry title is "Delta Atlas"\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_x_run_in_eprint(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={2305.XXXX}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 2305.XXXX: placeholder digits (three or more X)\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_x_run_in_doi_lowercase(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/xxx}}', LIBRARY), ('a: placeholder-or-malformed-id: doi 10.1000/xxx: placeholder digits (three or more X)\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_x_run_inside_a_word_not_flagged(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/abcxxxdef}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_two_x_not_flagged(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/xx1}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_arxiv_month_13(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={2313.01234}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 2313.01234: month is not 01 to 12\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_month_00(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={2300.01234}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 2300.01234: month is not 01 to 12\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_four_digits_from_1501(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={2403.123}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 2403.123: number must have 5 digits from 1501\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_five_digits_before_1501(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={1405.12345}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 1405.12345: number must have 4 digits from 0704 to 1412\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_boundaries_1501_and_1412_ok(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={1501.12345}}\n\n@misc{b, title={Delta Atlas}, eprint={1412.1234}}\n', LIBRARY), ('summary: 0 findings, 0 info, 2 entries\n', 0))

    def test_check_arxiv_before_0704(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={0603.01234}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 0603.01234: arXiv ids start at 0704\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_version_v0(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Beta Notes on Lakes}, eprint={2403.01234v0}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 2403.01234v0: version v0 is not allowed\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_version_v3_ok(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Beta Notes on Lakes}, eprint={2403.01234v3}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_eprint_not_an_arxiv_id(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={abc}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint abc: not an arXiv identifier\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_old_style_month_validation(self) -> None:
        for month in ('00', '13'):
            output, code = check_texts('@misc{a, title={Delta Atlas}, eprint={hep-th/99' + month + '999}}', LIBRARY)
            self.assertEqual(code, 1)
            self.assertIn('month is not 01 to 12', output)
        for month in ('01', '12'):
            output, code = check_texts('@misc{a, title={Delta Atlas}, eprint={hep-th/99' + month + '999}}', LIBRARY)
            self.assertEqual(code, 0)
            self.assertIn('info old-style-id', output)

    def test_non_arxiv_eprint_is_not_validated_or_used_to_match(self) -> None:
        for field in ('archiveprefix', 'eprinttype'):
            output, code = check_texts('@misc{a, title={Delta Atlas}, eprint={1234567}, ' + field + '={JSTOR}}', LIBRARY)
            self.assertEqual(code, 0)
            self.assertNotIn('malformed-id', output)
            output, code = check_texts('@misc{a, title={Different Title}, eprint={2403.01234}, ' + field + '={JSTOR}}', LIBRARY)
            self.assertEqual(code, 1)
            self.assertIn('not-in-library', output)
        output, code = check_texts('@misc{a, title={Delta Atlas}, eprint={bad}, archiveprefix={ArXiV}}', LIBRARY)
        self.assertEqual(code, 1)
        self.assertIn('malformed-id', output)
        for metadata in ('archiveprefix={{arXiv}}', 'eprinttype={{Ar}{Xiv}}'):
            output, code = check_texts('@misc{a, title={Delta Atlas}, eprint={bad}, ' + metadata + '}', LIBRARY)
            self.assertEqual(code, 1)
            self.assertIn('malformed-id', output)

    def test_check_old_style_id_is_info_only(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={math.GT/0309136}}', LIBRARY), ('a: info old-style-id: eprint math.GT/0309136 is an old-style arXiv id\nsummary: 0 findings, 1 info, 1 entries\n', 0))

    def test_old_style_zero_version_is_invalid(self) -> None:
        from bib_library_check.check import id_problem
        for value in ('hep-th/9901001v0', 'hep-th/9901001v00'):
            self.assertEqual(id_problem(value), 'version v0 is not allowed')
        self.assertIsNone(id_problem('hep-th/9901001v01'))

    def test_check_doi_without_slash(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000lake}}', LIBRARY), ('a: placeholder-or-malformed-id: doi 10.1000lake: DOI has no "/"\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_doi_empty_suffix(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/}}', LIBRARY), ('a: placeholder-or-malformed-id: doi 10.1000/: DOI has an empty suffix after "/"\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_doi_with_whitespace(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.1000/lake 2024}}', LIBRARY), ('a: placeholder-or-malformed-id: doi 10.1000/lake 2024: DOI has whitespace\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_doi_non_10_prefix_is_info_only(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={11.2000/abc}}', LIBRARY), ('a: info non-10-prefix: doi 11.2000/abc does not start with 10.\nsummary: 0 findings, 1 info, 1 entries\n', 0))

    def test_check_doi_url_prefix_removed_in_message(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={https://doi.org/10.1000}}', LIBRARY), ('a: placeholder-or-malformed-id: doi 10.1000: DOI has no "/"\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_doi_with_bad_month(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={10.48550/arXiv.2313.01234}}', LIBRARY), ('a: placeholder-or-malformed-id: doi 10.48550/arXiv.2313.01234: month is not 01 to 12\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_arxiv_url_with_bad_month(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, url={https://arxiv.org/abs/2313.01234}}', LIBRARY), ('a: placeholder-or-malformed-id: url 2313.01234: month is not 01 to 12\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_url_that_is_not_arxiv_ignored(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, url={https://example.org/abs/2313.01234}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_placeholder_firstname_lastname(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, author={Firstname Lastname}}', LIBRARY), ('a: placeholder-or-malformed-id: author Firstname Lastname: placeholder name\na: author-mismatch: 1 of 1 author family names are not in the library record\nsummary: 2 findings, 0 info, 1 entries\n', 1))

    def test_check_author_placeholder_comma_form(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, author={Dos Santos, D and Last, First}}', LIBRARY), ('a: placeholder-or-malformed-id: author Last, First: placeholder name\na: author-mismatch: 1 of 2 author family names are not in the library record\nsummary: 2 findings, 0 info, 1 entries\n', 1))

    def test_check_author_placeholder_lowercase_not_flagged(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, author={Dos Santos, D and first last}}', LIBRARY), ('a: author-mismatch: 1 of 2 author family names are not in the library record\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_author_placeholder_only_first_reported(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, author={First Last and Firstname Lastname and Dos Santos, D}}', LIBRARY), ('a: placeholder-or-malformed-id: author First Last: placeholder name\na: author-mismatch: 2 of 3 author family names are not in the library record\nsummary: 2 findings, 0 info, 1 entries\n', 1))

    def test_check_author_all_missing(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={Smith, J}}', LIBRARY), ('a: author-mismatch: 1 of 1 author family names are not in the library record\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_author_half_missing_is_flagged(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={Ng, A and Zed, Z}}', LIBRARY), ('a: author-mismatch: 1 of 2 author family names are not in the library record\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_author_less_than_half_missing_ok(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={Ng, A and Berg, B and Zed, Z}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_forms_comma_and_space_ok(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={A Ng and Berg, B}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_others_ignored(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={Ng, A and others}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_literal_record_and_braced_name(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Gamma Survey of Seas}, author={{Sea Group}}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_multiword_family_by_comma(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, author={Dos Santos, D}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_multiword_family_by_space_uses_last_word(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, author={D Dos Santos}}', LIBRARY), ('a: author-mismatch: 1 of 1 author family names are not in the library record\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_author_check_skipped_without_authors(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}}', LIBRARY), ('summary: 0 findings, 0 info, 1 entries\n', 0))

    def test_check_author_check_skipped_when_not_in_library(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Nothing Here}, author={Smith, J}}', LIBRARY), ('a: not-in-library: no library record has this DOI, arXiv id or title\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_author_rule_b_three_entries(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={X, A}}\n\n@misc{b, title={Beta Notes on Lakes}, author={X, A}}\n\n@misc{c, title={Delta Atlas}, author={X, A}}\n', LIBRARY), ('a: author-mismatch: 1 of 1 author family names are not in the library record\nb: author-mismatch: 1 of 1 author family names are not in the library record\nc: author-mismatch: 1 of 1 author family names are not in the library record\nauthor-rule-b: 3 entries have 50% or more author family names missing from the library (EMNLP 2026 criterion (b))\nsummary: 4 findings, 0 info, 3 entries\n', 1))

    def test_check_author_rule_b_two_entries_no_extra_line(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Alpha Study of Rivers}, author={X, A}}\n\n@misc{b, title={Beta Notes on Lakes}, author={X, A}}\n', LIBRARY), ('a: author-mismatch: 1 of 1 author family names are not in the library record\nb: author-mismatch: 1 of 1 author family names are not in the library record\nsummary: 2 findings, 0 info, 2 entries\n', 1))

    def test_check_output_order_within_an_entry(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Quantum Gravity for Cats}, author={X, A}, eprint={2403.01234v0}, doi={10.1000/alpha.1}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint 2403.01234v0: version v0 is not allowed\na: identifier-mismatch: doi 10.1000/alpha.1 belongs to "Alpha Study of Rivers", but the entry title is "Quantum Gravity for Cats"\na: author-mismatch: 1 of 1 author family names are not in the library record\nsummary: 3 findings, 0 info, 1 entries\n', 1))

    def test_check_long_and_non_ascii_values_are_cut_and_replaced(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, eprint={zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzé}}', LIBRARY), ('a: placeholder-or-malformed-id: eprint zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz...: not an arXiv identifier\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_library_empty_list_nothing_matches(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}}', '[]'), ('a: not-in-library: no library record has this DOI, arXiv id or title\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_library_item_without_fields_never_matches(self) -> None:
        self.assertEqual(check_texts('@misc{a, year={2024}}', '[{}]'), ('a: not-in-library: no library record has this DOI, arXiv id or title\nsummary: 1 findings, 0 info, 1 entries\n', 1))

    def test_check_findings_and_info_counted_separately(self) -> None:
        self.assertEqual(check_texts('@misc{a, title={Delta Atlas}, doi={11.2000/abc}}\n\n@misc{b, title={Nope}}\n', LIBRARY), ('a: info non-10-prefix: doi 11.2000/abc does not start with 10.\nb: not-in-library: no library record has this DOI, arXiv id or title\nsummary: 1 findings, 1 info, 2 entries\n', 1))


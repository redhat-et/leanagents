"""Tests for quality.py. Usage: uv run scripts/test_quality.py"""

import unittest

import quality


def answers(**given):
    """Answers to three questions; each value is (answer, quote)."""
    return {k: dict(zip(("answer", "quote"), given.get(k, (None, None))))
            for k in ("parties", "audit_rights", "governing_law")}


LABELS = {"parties": ["Acme"], "audit_rights": [],
          "governing_law": ["governed by the laws of Ohio", "Ohio law applies"]}


class QuoteMatch(unittest.TestCase):
    def test_ignores_case_and_punctuation(self):
        self.assertTrue(quality.quote_matches("Governed by the LAWS of Ohio.", LABELS["governing_law"]))

    def test_half_of_the_words_is_enough(self):
        self.assertTrue(quality.quote_matches("a b", ["a b c d"]))

    def test_less_than_half_is_not(self):
        self.assertFalse(quality.quote_matches("a", ["a b c"]))

    def test_no_quote(self):
        self.assertFalse(quality.quote_matches(None, ["a"]))
        self.assertFalse(quality.quote_matches("...", ["a"]))


class Score(unittest.TestCase):
    def test_counts_only_labeled_clauses(self):
        got = quality.score([(LABELS, answers(
            parties=("Acme", "x"), audit_rights=("No, none", None),
            governing_law=("Ohio", "Ohio law applies")))])
        self.assertEqual((got.found, got.labeled), (2, 2))

    def test_counts_answers_where_nothing_is_marked(self):
        got = quality.score([(LABELS, answers(audit_rights=("No, none", None))),
                             (LABELS, answers())])
        self.assertEqual((got.unlabeled_answers, got.unlabeled), (1, 2))

    def test_quotes_skip_parties_and_count_missing_answers(self):
        got = quality.score([(LABELS, answers(parties=("Acme", "Acme")))])
        self.assertEqual((got.matching, got.quotable), (0, 1))


class Agreement(unittest.TestCase):
    def test_between_runs_compares_every_pair(self):
        yes, no = answers(parties=("Acme", "x")), answers()
        # yes/yes agrees on 3 of 3 questions, yes/no on 2 of 3
        self.assertAlmostEqual(quality.agreement({"01": [yes]}, {"01": [yes, no]}), 5 / 6)

    def test_within_a_run_skips_the_same_answer(self):
        yes, no = answers(parties=("Acme", "x")), answers()
        self.assertAlmostEqual(quality.agreement({"01": [yes, no]}), 2 / 3)

    def test_one_agent_has_nothing_to_compare(self):
        self.assertIsNone(quality.agreement({"01": [answers()]}))


if __name__ == "__main__":
    unittest.main()

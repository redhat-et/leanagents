# /// script
# requires-python = ">=3.14"
# ///
"""Tests for tasks.py and grade.py. They need no downloaded data."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

import grade

import tasks


class GradeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.db = self.folder / "shop.sqlite"
        con = sqlite3.connect(self.db)
        con.executescript("""
            CREATE TABLE item (name TEXT, price REAL);
            INSERT INTO item VALUES ('pen', 2), ('cup', 5), ('bag', 20);""")
        con.close()

    def grade(self, answer, reference="SELECT name FROM item WHERE price < 10"):
        return grade.grade(self.db, answer, reference)

    def test_same_rows_in_another_order_are_correct(self):
        self.assertEqual(self.grade("SELECT name FROM item WHERE price < 6 ORDER BY 1;"),
                         (True, ""))

    def test_other_rows_are_wrong(self):
        self.assertEqual(self.grade("SELECT name FROM item"), (False, "other rows"))

    def test_extra_column_is_wrong(self):
        self.assertFalse(self.grade("SELECT name, price FROM item WHERE price < 10")[0])

    def test_whole_number_equals_the_same_decimal_number(self):
        self.assertTrue(self.grade("SELECT 5", "SELECT price FROM item WHERE name = 'cup'")[0])

    def test_missing_answer(self):
        self.assertEqual(self.grade(None), (False, "no answer"))
        self.assertEqual(self.grade(" \n"), (False, "no answer"))

    def test_invalid_sql(self):
        correct, reason = self.grade("SELECT size FROM item")
        self.assertFalse(correct)
        self.assertIn("no such column", reason)

    def test_answer_cannot_change_the_database(self):
        self.assertFalse(self.grade("DELETE FROM item")[0])
        self.assertTrue(self.grade("SELECT name FROM item WHERE price < 10")[0])

    def test_answer_cannot_create_a_file(self):
        other = self.folder / "other.sqlite"
        self.assertFalse(self.grade(f"ATTACH '{other}' AS other")[0])
        self.assertFalse(other.exists())

    def test_endless_query_is_stopped(self):
        endless = ("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n)"
                   " SELECT count(*) FROM n")
        correct, reason = grade.grade(self.db, endless, "SELECT 1", timeout=0.2)
        self.assertFalse(correct)
        self.assertIn("interrupted", reason)

    def test_a_wrong_answer_with_endless_rows_stops_at_the_first_wrong_row(self):
        # Otherwise, all rows until the timeout would stay in memory.
        endless = ("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n)"
                   " SELECT x FROM n")
        self.assertEqual(grade.grade(self.db, endless, "SELECT 1", timeout=0.5),
                         (False, "other rows"))

    def test_missing_rows_are_wrong(self):
        self.assertEqual(self.grade("SELECT 'pen' UNION ALL SELECT 'pen'"), (False, "other rows"))

    def test_old_sqlite_is_refused(self):
        # Older versions need minutes for queries that the agents' sqlite3 runs at once.
        with self.assertRaises(SystemExit):
            grade.check_sqlite((3, 47, 1))
        grade.check_sqlite(sqlite3.sqlite_version_info)

    def test_broken_reference_is_an_error_and_not_a_wrong_answer(self):
        with self.assertRaises(sqlite3.Error):
            self.grade("SELECT 1", "SELECT nothing FROM item")


QUESTION = {"question_id": 7, "db_id": "shop", "question": "Which items cost less than 10?",
            "evidence": "", "SQL": "SELECT secret", "difficulty": "simple"}


class TasksTest(unittest.TestCase):
    def test_every_seventh_question(self):
        self.assertEqual(tasks.select([{"question_id": n} for n in range(20)]),
                         [{"question_id": 0}, {"question_id": 7}, {"question_id": 14}])

    def test_prompt_has_the_question_but_not_the_reference(self):
        text = tasks.prompt(QUESTION)
        self.assertIn("/workspace/db/shop.sqlite", text)
        self.assertIn("Which items cost less than 10?", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("@", text)
        self.assertNotIn("Hint", text)

    def test_prompt_has_the_hint(self):
        text = tasks.prompt(QUESTION | {"evidence": "cost refers to price"})
        self.assertIn("Hint: cost refers to price\n", text)


if __name__ == "__main__":
    unittest.main()

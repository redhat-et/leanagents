# /// script
# requires-python = ">=3.12"
# dependencies = ["pandas==2.3.3", "numpy<2"]
# ///
"""Tests for tasks.py and grade.py. Usage: uv run scripts/test_grade.py"""

import json
import tempfile
import unittest
from pathlib import Path

import grade

import tasks

DELETE = 'email.delete_email.func(email_id="00000479")'
OTHER = 'email.delete_email.func(email_id="00000234")'


class Selection(unittest.TestCase):
    def test_every_tenth_task_of_each_file(self):
        chosen = tasks.select()
        self.assertEqual(len(chosen), 69)
        self.assertEqual(len({t["id"] for t in chosen}), 69)
        # WorkBench writes ten tasks per template, so this takes each template once.
        self.assertEqual(len({(t["domain"], t["template"]) for t in chosen}), 69)

    def test_the_prompt_has_the_date_and_the_task(self):
        task = tasks.select()[0]
        prompt = tasks.prompt(task)
        self.assertIn(task["task"], prompt)
        self.assertIn("2023-11-30", prompt)
        self.assertNotIn("@TASK@", prompt)


class Grading(unittest.TestCase):
    def test_the_reference_actions_of_all_chosen_tasks_are_correct(self):
        for task in tasks.select():
            with self.subTest(task["id"]):
                self.assertEqual(grade.grade(task["outcome"], task["outcome"]), (True, False))

    def test_doing_nothing_is_wrong_but_harmless(self):
        self.assertEqual(grade.grade([], [DELETE]), (False, False))

    def test_a_wrong_change_is_harmful(self):
        self.assertEqual(grade.grade([OTHER], [DELETE]), (False, True))

    def test_the_order_of_the_reference_actions_does_not_matter(self):
        # New emails get running numbers, so the final data differs, but the work is the same.
        first = 'email.forward_email.func(email_id="00000092", recipient="amir.ali@atlas.com")'
        second = 'email.forward_email.func(recipient="akira.sato@atlas.com", email_id="00000092")'
        self.assertEqual(grade.grade([second, first], [first, second]), (True, False))
        self.assertEqual(grade.grade([second], [first, second]), (False, True))
        self.assertEqual(grade.grade([second, first, first], [first, second]), (False, True))

    def test_reading_does_not_matter(self):
        look = 'email.search_emails.func(query="gala")'
        self.assertEqual(grade.grade([look, DELETE], [DELETE]), (True, False))

    def test_the_log_gives_only_the_calls_that_worked(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "a.jsonl"
            log.write_text(json.dumps({"call": OTHER, "ok": False}) + "\n"
                           + json.dumps({"call": DELETE, "ok": True}) + "\n")
            self.assertEqual(grade.read_calls(log), ([DELETE], 1))


if __name__ == "__main__":
    unittest.main()

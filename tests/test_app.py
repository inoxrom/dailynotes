import tempfile
import unittest
from datetime import date
from pathlib import Path

import app


class DailyNotesTests(unittest.TestCase):
    def test_new_note_carries_forward_only_incomplete_tasks_per_list(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            previous_day = date(2026, 12, 12)
            new_day = date(2026, 12, 13)
            app.save_note(
                previous_day,
                [
                    {
                        "title": "Work",
                        "tasks": [
                            {"text": "Finish the report", "done": False},
                            {"text": "Send the email", "done": True},
                        ],
                    },
                    {
                        "title": "Home",
                        "tasks": [{"text": "Water the plants", "done": True}],
                    },
                ],
                notes_dir,
            )

            lists = app.get_or_create_note(new_day, notes_dir)

            self.assertEqual(
                lists,
                [{"title": "Work", "tasks": [{"text": "Finish the report", "done": False}]}],
            )
            self.assertTrue((notes_dir / "20261213.md").exists())
            self.assertEqual(
                (notes_dir / "20261213.md").read_text(encoding="utf-8"),
                "# Sunday, December 13, 2026\n\n"
                "## Work\n\n"
                "- [ ] Finish the report\n",
            )

    def test_new_day_uses_most_recent_note_when_previous_date_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            app.save_note(
                date(2026, 12, 10),
                [{"title": "Work", "tasks": [{"text": "Follow up", "done": False}]}],
                notes_dir,
            )

            lists = app.get_or_create_note(date(2026, 12, 13), notes_dir)

            self.assertEqual(
                lists,
                [{"title": "Work", "tasks": [{"text": "Follow up", "done": False}]}],
            )

    def test_existing_note_is_loaded_without_regenerating_it(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            day = date(2026, 12, 13)
            original = "# Existing note\n\n- [x] Already done\n"
            (notes_dir / "20261213.md").write_text(original, encoding="utf-8")

            lists = app.get_or_create_note(day, notes_dir)

            self.assertEqual(
                lists,
                [{"title": "Tasks", "tasks": [{"text": "Already done", "done": True}]}],
            )
            self.assertEqual((notes_dir / "20261213.md").read_text(encoding="utf-8"), original)

    def test_multiple_lists_round_trip_to_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            day = date(2026, 12, 13)
            lists = [
                {"title": "Work", "tasks": [{"text": "Review draft", "done": False}]},
                {"title": "Tasks", "tasks": []},
                {"title": "Home", "tasks": [{"text": "Buy groceries", "done": True}]},
            ]

            app.save_note(day, lists, notes_dir)

            self.assertEqual(app.parse_lists((notes_dir / "20261213.md").read_text("utf-8")), lists)

    def test_empty_note_stays_empty_after_all_lists_are_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            day = date(2026, 12, 13)

            app.save_note(day, [], notes_dir)

            self.assertEqual(app.get_or_create_note(day, notes_dir), [])

    def test_invalid_calendar_date_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            app.parse_date("20260230")

    def test_month_listing_ignores_non_date_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            (notes_dir / "20261213.md").write_text("# Note\n", encoding="utf-8")
            (notes_dir / "20261313.md").write_text("# Invalid date\n", encoding="utf-8")
            (notes_dir / "readme.md").write_text("# Not a daily note\n", encoding="utf-8")

            days = app.note_days_for_month(2026, 12, notes_dir)

            self.assertEqual(days, ["20261213"])

    def test_history_returns_all_valid_note_dates_newest_first(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            notes_dir = Path(temporary_directory)
            for name in ("20261210.md", "20251213.md", "20261313.md", "readme.md"):
                (notes_dir / name).write_text("# Note\n", encoding="utf-8")

            days = app.all_note_days(notes_dir)

            self.assertEqual(days, ["20261210", "20251213"])


if __name__ == "__main__":
    unittest.main()

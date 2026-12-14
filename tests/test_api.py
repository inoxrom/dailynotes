import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import app


class DailyNotesApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.original_notes_dir = app.NOTES_DIR
        app.NOTES_DIR = Path(self.temporary_directory.name)
        self.server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.DailyNotesHandler)
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=3)
        app.NOTES_DIR = self.original_notes_dir
        self.temporary_directory.cleanup()

    def request_json(self, path: str, method: str = "GET", payload: dict | None = None) -> dict:
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read())

    def save_lists(self, lists: list[dict]) -> dict:
        return self.request_json(
            "/api/note?date=20261213",
            method="POST",
            payload={"lists": lists},
        )

    def test_removed_task_stays_removed_after_loading_note_again(self) -> None:
        initial_lists = [
            {
                "title": "Work",
                "tasks": [
                    {"text": "Keep this", "done": False},
                    {"text": "Remove this", "done": False},
                ],
            }
        ]
        self.save_lists(initial_lists)

        updated_lists = [
            {"title": "Work", "tasks": [{"text": "Keep this", "done": False}]}
        ]
        self.save_lists(updated_lists)
        loaded_note = self.request_json("/api/note?date=20261213")

        self.assertEqual(loaded_note["lists"], updated_lists)

    def test_deleted_list_and_its_tasks_stay_deleted_after_loading_note_again(self) -> None:
        self.save_lists([
            {"title": "Work", "tasks": [{"text": "Finish report", "done": False}]},
            {"title": "Home", "tasks": [{"text": "Buy groceries", "done": False}]},
        ])

        remaining_lists = [
            {"title": "Home", "tasks": [{"text": "Buy groceries", "done": False}]}
        ]
        self.save_lists(remaining_lists)
        loaded_note = self.request_json("/api/note?date=20261213")

        self.assertEqual(loaded_note["lists"], remaining_lists)

    def test_deleting_last_list_keeps_note_empty(self) -> None:
        self.save_lists([
            {"title": "Work", "tasks": [{"text": "Finish report", "done": False}]}
        ])

        self.save_lists([])
        loaded_note = self.request_json("/api/note?date=20261213")

        self.assertEqual(loaded_note["lists"], [])
        self.assertEqual(
            (Path(self.temporary_directory.name) / "20261213.md").read_text(encoding="utf-8"),
            "# Sunday, December 13, 2026\n",
        )

    def test_oversized_json_body_returns_http_413(self) -> None:
        body = b" " * (app.MAX_REQUEST_SIZE + 1)
        request = urllib.request.Request(
            f"{self.base_url}/api/note?date=20261213",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request, timeout=5)

        self.assertEqual(error.exception.code, 413)


if __name__ == "__main__":
    unittest.main()

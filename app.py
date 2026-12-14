import argparse
import json
import re
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT_DIR = Path(__file__).resolve().parent
NOTES_DIR = ROOT_DIR / "notes"
STATIC_DIR = ROOT_DIR / "static"
DATE_FORMAT = "%Y%m%d"
TASK_PATTERN = re.compile(r"^- \[([ xX])\] (.*)$")
LIST_HEADER_PATTERN = re.compile(r"^## (.+)$")
DATE_PATTERN = re.compile(r"^\d{8}$")
MAX_REQUEST_SIZE = 64 * 1024
MAX_TASK_LENGTH = 500
MAX_LIST_TITLE_LENGTH = 100


class RequestBodyTooLargeError(Exception):
    """Signal that a request exceeds the app's JSON body size limit.

    Example: a 65,537-byte request raises this error when the limit is 65,536.
    """


def parse_date(value: str) -> date:
    """Convert a YYYYMMDD string into a calendar date.

    Example: `parse_date("20261214")` returns `date(2026, 12, 14)`.
    """
    if not DATE_PATTERN.fullmatch(value):
        raise ValueError("Date must use the YYYYMMDD format.")
    try:
        parsed = datetime.strptime(value, DATE_FORMAT).date()
    except ValueError as error:
        raise ValueError("Date is not a valid calendar day.") from error
    if parsed.strftime(DATE_FORMAT) != value:
        raise ValueError("Date is not a valid calendar day.")
    return parsed


def parse_lists(markdown: str) -> list[dict[str, object]]:
    """Read titled checkbox lists from Markdown, including older untitled notes.

    Example: `parse_lists("## Work\\n- [ ] Email")` returns
    `[{"title": "Work", "tasks": [{"text": "Email", "done": False}]}]`.
    """
    lists = []
    current_list = {"title": "Tasks", "tasks": []}
    has_explicit_header = False
    for line in markdown.splitlines():
        header_match = LIST_HEADER_PATTERN.fullmatch(line)
        if header_match:
            if current_list["tasks"] or has_explicit_header:
                lists.append(current_list)
            current_list = {"title": header_match.group(1), "tasks": []}
            has_explicit_header = True
            continue
        match = TASK_PATTERN.fullmatch(line)
        if match:
            current_list["tasks"].append(
                {"text": match.group(2), "done": match.group(1).lower() == "x"}
            )
    if current_list["tasks"] or has_explicit_header:
        lists.append(current_list)
    return lists


def normalize_task(task: object) -> dict[str, object]:
    """Validate one task and normalize its text and completion state.

    Example: `normalize_task({"text": "  Email  ", "done": False})` returns
    `{"text": "Email", "done": False}`.
    """
    if not isinstance(task, dict):
        raise ValueError("Each task must contain text and a completion state.")
    text = task.get("text")
    done = task.get("done")
    if not isinstance(text, str) or not isinstance(done, bool):
        raise ValueError("Each task must contain text and a completion state.")
    text = " ".join(text.split()).strip()
    if not text:
        raise ValueError("Task text cannot be empty.")
    if len(text) > MAX_TASK_LENGTH:
        raise ValueError(f"Task text cannot exceed {MAX_TASK_LENGTH} characters.")
    return {"text": text, "done": done}


def normalize_lists(lists: object) -> list[dict[str, object]]:
    """Validate titled lists and normalize each contained task.

    Example: `normalize_lists([{"title": "Work", "tasks": []}])` returns
    `[{"title": "Work", "tasks": []}]`.
    """
    if not isinstance(lists, list):
        raise ValueError("Lists must be a list.")

    normalized = []
    for item in lists:
        if not isinstance(item, dict):
            raise ValueError("Each list must contain a title and tasks.")
        title = item.get("title")
        tasks = item.get("tasks")
        if not isinstance(title, str) or not isinstance(tasks, list):
            raise ValueError("Each list must contain a title and tasks.")
        title = " ".join(title.split()).strip()
        if not title:
            raise ValueError("List titles cannot be empty.")
        if len(title) > MAX_LIST_TITLE_LENGTH:
            raise ValueError(f"List titles cannot exceed {MAX_LIST_TITLE_LENGTH} characters.")
        normalized_tasks = [normalize_task(task) for task in tasks]
        normalized.append({"title": title, "tasks": normalized_tasks})
    return normalized


def format_note(day: date, lists: list[dict[str, object]]) -> str:
    """Render validated lists as a dated Markdown document.

    Example: December 14 with one unfinished `Email` task in `Work` returns
    `# Monday, December 14, 2026\\n\\n## Work\\n\\n- [ ] Email\\n`.
    """
    title = day.strftime("%A, %B %d, %Y")
    lines = [f"# {title}", ""]
    for index, item in enumerate(lists):
        if index:
            lines.append("")
        lines.extend([f"## {item['title']}", ""])
        lines.extend(
            f"- [{'x' if task['done'] else ' '}] {task['text']}"
            for task in item["tasks"]
        )
    return "\n".join(lines).rstrip() + "\n"


def save_note(day: date, lists: object, notes_dir: Path = NOTES_DIR) -> list[dict[str, object]]:
    """Validate and persist one date's lists as YYYYMMDD.md.

    Example: saving `date(2026, 12, 14)` writes `20261214.md` and returns
    the normalized lists that were saved.
    """
    normalized = normalize_lists(lists)
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / f"{day.strftime(DATE_FORMAT)}.md").write_text(
        format_note(day, normalized), encoding="utf-8"
    )
    return normalized


def find_latest_note_before(day: date, notes_dir: Path) -> Path | None:
    """Find the newest valid daily note earlier than the requested date.

    Example: searching before December 14 returns `20261213.md` when it is
    the latest earlier note, or `None` when no earlier note exists.
    """
    previous_notes = []
    for candidate in notes_dir.glob("????????.md"):
        try:
            candidate_day = parse_date(candidate.stem)
        except ValueError:
            continue
        if candidate_day < day:
            previous_notes.append((candidate_day, candidate))
    if not previous_notes:
        return None
    return max(previous_notes, key=lambda item: item[0])[1]


def carry_over_lists(lists: list[dict[str, object]]) -> list[dict[str, object]]:
    """Keep only unfinished tasks while retaining their original list titles.

    Example: a `Work` list with one completed and one unfinished task returns
    a `Work` list containing only the unfinished task.
    """
    return [
        {
            "title": item["title"],
            "tasks": [task for task in item["tasks"] if not task["done"]],
        }
        for item in lists
        if any(not task["done"] for task in item["tasks"])
    ]


def get_or_create_note(day: date, notes_dir: Path = NOTES_DIR) -> list[dict[str, object]]:
    """Load a note or create it from the most recent earlier note.

    Example: opening December 14 with no note copies unfinished lists from
    December 13 into a new `20261214.md`; completed tasks are left behind.
    """
    notes_dir.mkdir(parents=True, exist_ok=True)
    note_path = notes_dir / f"{day.strftime(DATE_FORMAT)}.md"
    if note_path.exists():
        return parse_lists(note_path.read_text(encoding="utf-8"))

    previous_path = find_latest_note_before(day, notes_dir)
    carried_lists = []
    if previous_path is not None:
        previous_lists = parse_lists(previous_path.read_text(encoding="utf-8"))
        carried_lists = carry_over_lists(previous_lists)
    if not carried_lists:
        carried_lists = [{"title": "Tasks", "tasks": []}]
    return save_note(day, carried_lists, notes_dir)


def valid_note_dates(notes_dir: Path = NOTES_DIR) -> list[date]:
    """Return all valid dates represented by Markdown filenames.

    Example: files `20261213.md` and `readme.md` produce
    `[date(2026, 12, 13)]`; invalid filenames are ignored.
    """
    notes_dir.mkdir(parents=True, exist_ok=True)
    days = []
    for candidate in notes_dir.glob("????????.md"):
        try:
            days.append(parse_date(candidate.stem))
        except ValueError:
            continue
    return sorted(days)


def all_note_days(notes_dir: Path = NOTES_DIR) -> list[str]:
    """Return every valid note filename, newest date first.

    Example: dates December 13 and 14 return `["20261214", "20261213"]`.
    """
    return [day.strftime(DATE_FORMAT) for day in reversed(valid_note_dates(notes_dir))]


def note_days_for_month(year: int, month: int, notes_dir: Path = NOTES_DIR) -> list[str]:
    """Return saved note dates in one month, oldest first.

    Example: `(2026, 12)` returns `["20261213", "20261214"]` for those
    two saved December notes.
    """
    return [
        day.strftime(DATE_FORMAT)
        for day in valid_note_dates(notes_dir)
        if day.year == year and day.month == month
    ]


class DailyNotesHandler(BaseHTTPRequestHandler):
    """Translate HTTP requests into daily-note operations and responses.

    Example: `GET /api/history` returns an HTTP 200 JSON response containing
    the saved dates, while storage and parsing are handled by module helpers.
    """

    def send_json(self, status: int, payload: dict[str, object]) -> None:
        """Serialize a payload and send it as a no-cache JSON response.

        Example: `send_json(200, {"ok": True})` sends HTTP 200 with body
        `{"ok": true}` and a JSON content type.
        """
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Dispatch a GET request to a static asset or API route.

        Example: `GET /api/history` is delegated to the history handler;
        `GET /missing` returns HTTP 404.
        """
        request = urlparse(self.path)
        if request.path == "/":
            self.send_static_file("index.html", "text/html; charset=utf-8")
            return
        static_assets = {
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            "/daily.js": ("daily.js", "text/javascript; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
        }
        asset = static_assets.get(request.path)
        if asset is not None:
            self.send_static_file(*asset)
            return

        if request.path == "/api/history":
            self._handle_get_history()
            return

        api_routes = {
            "/api/note": self._handle_get_note,
            "/api/month": self._handle_get_month,
        }
        handler = api_routes.get(request.path)
        if handler is not None:
            handler(request.query)
            return
        self.send_json(404, {"error": "Not found."})

    def _handle_get_note(self, query: str) -> None:
        """Load or create the requested date's note and return its lists.

        Example: query `date=20261214` returns
        `{"date":"20261214","lists":[{"title":"Tasks","tasks":[]}]}`.
        """
        try:
            date_value = self.single_query_value(query, "date")
            day = parse_date(date_value)
            lists = get_or_create_note(day, NOTES_DIR)
            self.send_json(200, {"date": date_value, "lists": lists})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except OSError as error:
            self.send_json(500, {"error": f"Could not read or create note: {error}"})

    def _handle_get_month(self, query: str) -> None:
        """Return saved note dates for a validated year and month.

        Example: query `year=2026&month=12` returns
        `{"notes":["20261213","20261214"]}` for matching notes.
        """
        try:
            year = int(self.single_query_value(query, "year"))
            month = int(self.single_query_value(query, "month"))
            date(year, month, 1)
            days = note_days_for_month(year, month, NOTES_DIR)
            self.send_json(200, {"notes": days})
        except (ValueError, OverflowError) as error:
            self.send_json(400, {"error": f"Invalid month: {error}"})
        except OSError as error:
            self.send_json(500, {"error": f"Could not list notes: {error}"})

    def _handle_get_history(self) -> None:
        """Return all saved note dates in newest-first order.

        Example: `GET /api/history` returns `{"notes":["20261214","20261213"]}`.
        """
        try:
            self.send_json(200, {"notes": all_note_days(NOTES_DIR)})
        except OSError as error:
            self.send_json(500, {"error": f"Could not list notes: {error}"})

    def do_POST(self) -> None:
        """Dispatch a POST request to the note-saving endpoint.

        Example: `POST /api/note?date=20261214` is accepted; another path
        returns HTTP 404 without reading or modifying a note.
        """
        request = urlparse(self.path)
        if request.path != "/api/note":
            self.send_json(404, {"error": "Not found."})
            return
        self._handle_save_note(request.query)

    def _read_json_body(self) -> object:
        """Read a size-limited JSON request body.

        Example: a body of `{"lists":[]}` with a valid content length returns
        the corresponding Python dictionary; oversized bodies raise
        `RequestBodyTooLargeError`.
        """
        content_length = self.headers.get("Content-Length", "")
        if not content_length.isdigit():
            raise ValueError("A valid Content-Length header is required.")
        if int(content_length) > MAX_REQUEST_SIZE:
            raise RequestBodyTooLargeError
        return json.loads(self.rfile.read(int(content_length)))

    def _handle_save_note(self, query: str) -> None:
        """Validate and persist lists from a date-specific POST request.

        Example: query `date=20261214` and body `{"lists":[]}` returns HTTP 200
        with `{"date":"20261214","lists":[]}` after saving the Markdown note.
        """
        try:
            date_value = self.single_query_value(query, "date")
            day = parse_date(date_value)
            payload = self._read_json_body()
            if not isinstance(payload, dict) or "lists" not in payload:
                raise ValueError("Request body must contain a lists array.")
            lists = save_note(day, payload["lists"], NOTES_DIR)
            self.send_json(200, {"date": date_value, "lists": lists})
        except RequestBodyTooLargeError:
            self.send_json(413, {"error": "Request is too large."})
        except (ValueError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
        except OSError as error:
            self.send_json(500, {"error": f"Could not save note: {error}"})

    @staticmethod
    def single_query_value(query: str, key: str) -> str:
        """Return exactly one non-empty value for a query-string key.

        Example: `single_query_value("date=20261214", "date")` returns
        `"20261214"`; missing or repeated values raise `ValueError`.
        """
        values = parse_qs(query).get(key, [])
        if len(values) != 1 or not values[0]:
            raise ValueError(f"Provide exactly one {key} value.")
        return values[0]

    def send_static_file(self, name: str, content_type: str) -> None:
        """Serve one known app asset with its content type.

        Example: `send_static_file("index.html", "text/html; charset=utf-8")`
        returns the page bytes with an HTTP 200 response.
        """
        path = STATIC_DIR / name
        try:
            body = path.read_bytes()
        except OSError as error:
            self.send_json(500, {"error": f"Could not read app file: {error}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def create_server(host: str, port: int) -> ThreadingHTTPServer:
    """Prepare note storage and bind an HTTP server to the requested address.

    Example: `create_server("127.0.0.1", 8000)` returns a server listening
    locally on port 8000.
    """
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    return ThreadingHTTPServer((host, port), DailyNotesHandler)


def serve(server: ThreadingHTTPServer, host: str, port: int) -> None:
    """Run the HTTP server until interrupted, then release its socket.

    Example: `serve(server, "127.0.0.1", 8000)` prints the local URL and
    serves requests until the user presses Ctrl+C.
    """
    print(f"Daily Notes is running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Daily Notes.")
    finally:
        server.server_close()


def main() -> None:
    """Parse command-line options and start the local app server.

    Example: `python app.py --port 8000` starts the app at
    `http://127.0.0.1:8000`.
    """
    parser = argparse.ArgumentParser(description="Run the local Daily Notes app.")
    parser.add_argument("--host", default="127.0.0.1", help="Interface to bind (default: localhost).")
    parser.add_argument("--port", type=int, default=8000, help="Port to use (default: 8000).")
    args = parser.parse_args()
    server = create_server(args.host, args.port)
    serve(server, args.host, args.port)


if __name__ == "__main__":
    main()

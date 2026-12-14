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


def parse_date(value: str) -> date:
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


def normalize_lists(lists: object) -> list[dict[str, object]]:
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
        normalized_tasks = []
        for task in tasks:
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
            normalized_tasks.append({"text": text, "done": done})
        normalized.append({"title": title, "tasks": normalized_tasks})
    return normalized


def save_note(day: date, lists: object, notes_dir: Path = NOTES_DIR) -> list[dict[str, object]]:
    normalized = normalize_lists(lists)
    notes_dir.mkdir(parents=True, exist_ok=True)
    title = day.strftime("%A, %B %d, %Y")
    lines = [f"# {title}", ""]
    for index, item in enumerate(normalized):
        if index:
            lines.append("")
        lines.extend([f"## {item['title']}", ""])
        lines.extend(
            f"- [{'x' if task['done'] else ' '}] {task['text']}"
            for task in item["tasks"]
        )
    (notes_dir / f"{day.strftime(DATE_FORMAT)}.md").write_text(
        "\n".join(lines).rstrip() + "\n", encoding="utf-8"
    )
    return normalized


def get_or_create_note(day: date, notes_dir: Path = NOTES_DIR) -> list[dict[str, object]]:
    notes_dir.mkdir(parents=True, exist_ok=True)
    note_path = notes_dir / f"{day.strftime(DATE_FORMAT)}.md"
    if note_path.exists():
        return parse_lists(note_path.read_text(encoding="utf-8"))

    previous_notes = []
    for candidate in notes_dir.glob("????????.md"):
        try:
            candidate_day = parse_date(candidate.stem)
        except ValueError:
            continue
        if candidate_day < day:
            previous_notes.append((candidate_day, candidate))

    carried_lists = []
    if previous_notes:
        _, previous_path = max(previous_notes, key=lambda item: item[0])
        carried_lists = [
            {
                "title": item["title"],
                "tasks": [task for task in item["tasks"] if not task["done"]],
            }
            for item in parse_lists(previous_path.read_text(encoding="utf-8"))
            if any(not task["done"] for task in item["tasks"])
        ]
    if not carried_lists:
        carried_lists = [{"title": "Tasks", "tasks": []}]
    return save_note(day, carried_lists, notes_dir)


def all_note_days(notes_dir: Path = NOTES_DIR) -> list[str]:
    notes_dir.mkdir(parents=True, exist_ok=True)
    days = []
    for candidate in notes_dir.glob("????????.md"):
        try:
            parse_date(candidate.stem)
        except ValueError:
            continue
        days.append(candidate.stem)
    return sorted(days, reverse=True)


def note_days_for_month(year: int, month: int, notes_dir: Path = NOTES_DIR) -> list[str]:
    notes_dir.mkdir(parents=True, exist_ok=True)
    days = []
    for candidate in notes_dir.glob("????????.md"):
        try:
            candidate_day = parse_date(candidate.stem)
        except ValueError:
            continue
        if candidate_day.year == year and candidate_day.month == month:
            days.append(candidate.stem)
    return sorted(days)


class DailyNotesHandler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        request = urlparse(self.path)
        if request.path == "/":
            self.send_static_file("index.html", "text/html; charset=utf-8")
            return
        if request.path in ("/app.js", "/daily.js", "/styles.css"):
            content_type = "text/javascript; charset=utf-8"
            if request.path.endswith(".css"):
                content_type = "text/css; charset=utf-8"
            self.send_static_file(request.path[1:], content_type)
            return
        if request.path == "/api/note":
            try:
                date_value = self.single_query_value(request.query, "date")
                day = parse_date(date_value)
                lists = get_or_create_note(day, NOTES_DIR)
                self.send_json(200, {"date": date_value, "lists": lists})
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": f"Could not read or create note: {error}"})
            return
        if request.path == "/api/month":
            try:
                year = int(self.single_query_value(request.query, "year"))
                month = int(self.single_query_value(request.query, "month"))
                date(year, month, 1)
                days = note_days_for_month(year, month, NOTES_DIR)
                self.send_json(200, {"notes": days})
            except (ValueError, OverflowError) as error:
                self.send_json(400, {"error": f"Invalid month: {error}"})
            except OSError as error:
                self.send_json(500, {"error": f"Could not list notes: {error}"})
            return
        if request.path == "/api/history":
            try:
                self.send_json(200, {"notes": all_note_days(NOTES_DIR)})
            except OSError as error:
                self.send_json(500, {"error": f"Could not list notes: {error}"})
            return
        self.send_json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        request = urlparse(self.path)
        if request.path != "/api/note":
            self.send_json(404, {"error": "Not found."})
            return

        try:
            date_value = self.single_query_value(request.query, "date")
            day = parse_date(date_value)
            content_length = self.headers.get("Content-Length", "")
            if not content_length.isdigit():
                raise ValueError("A valid Content-Length header is required.")
            if int(content_length) > MAX_REQUEST_SIZE:
                self.send_json(413, {"error": "Request is too large."})
                return
            payload = json.loads(self.rfile.read(int(content_length)))
            if not isinstance(payload, dict) or "lists" not in payload:
                raise ValueError("Request body must contain a lists array.")
            lists = save_note(day, payload["lists"], NOTES_DIR)
            self.send_json(200, {"date": date_value, "lists": lists})
        except (ValueError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
        except OSError as error:
            self.send_json(500, {"error": f"Could not save note: {error}"})

    @staticmethod
    def single_query_value(query: str, key: str) -> str:
        values = parse_qs(query).get(key, [])
        if len(values) != 1 or not values[0]:
            raise ValueError(f"Provide exactly one {key} value.")
        return values[0]

    def send_static_file(self, name: str, content_type: str) -> None:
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Daily Notes app.")
    parser.add_argument("--host", default="127.0.0.1", help="Interface to bind (default: localhost).")
    parser.add_argument("--port", type=int, default=8000, help="Port to use (default: 8000).")
    args = parser.parse_args()

    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), DailyNotesHandler)
    print(f"Daily Notes is running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Daily Notes.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

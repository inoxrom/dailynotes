import re
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT_DIR / "static"


class PageStructureParser(HTMLParser):
    VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__()
        self.nodes = []
        self.stack = []

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        node = {
            "tag": tag,
            "attributes": dict(attributes),
            "parent": self.stack[-1] if self.stack else None,
        }
        self.nodes.append(node)
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(len(self.nodes) - 1)

    def handle_startendtag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attributes)
        if tag not in self.VOID_ELEMENTS:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.nodes[self.stack[index]]["tag"] == tag:
                del self.stack[index:]
                return


class DailyNotesRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        cls.css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
        cls.js = (STATIC_DIR / "daily.js").read_text(encoding="utf-8")
        cls.parser = PageStructureParser()
        cls.parser.feed(cls.html)

    def test_calendar_history_and_note_render_as_three_app_columns(self) -> None:
        nodes = self.parser.nodes
        calendar = next(
            node for node in nodes
            if node["tag"] == "aside" and node["attributes"].get("aria-label") == "Calendar"
        )
        history = next(
            node for node in nodes
            if node["tag"] == "aside"
            and node["attributes"].get("aria-labelledby") == "history-title"
        )
        note = next(node for node in nodes if node["tag"] == "main")
        shell = next(
            node for node in nodes
            if node["attributes"].get("class") == "app-shell"
        )
        shell_index = nodes.index(shell)
        self.assertEqual(calendar["parent"], shell_index)
        self.assertEqual(history["parent"], shell_index)
        self.assertEqual(note["parent"], shell_index)
        self.assertLess(nodes.index(calendar), nodes.index(history))
        self.assertLess(nodes.index(history), nodes.index(note))

    def test_calendar_history_and_named_list_controls_have_accessible_markup(self) -> None:
        ids = {
            node["attributes"].get("id"): node
            for node in self.parser.nodes
            if node["attributes"].get("id")
        }
        self.assertEqual(ids["calendar-days"]["attributes"].get("role"), "group")
        self.assertEqual(ids["history-list"]["tag"], "nav")
        self.assertEqual(ids["history-list"]["attributes"].get("aria-label"), "Past daily notes")
        self.assertEqual(ids["list-container"]["tag"], "div")
        self.assertEqual(ids["add-list-form"]["tag"], "form")
        self.assertEqual(ids["new-list-title"]["attributes"].get("maxlength"), "100")

    def test_required_styles_and_responsive_layout_are_present(self) -> None:
        self.assertRegex(self.css, r"\.calendar-cell\.is-selected\s*\{")
        self.assertRegex(self.css, r"\.history-day\.is-selected\s*\{")
        date_heading = re.search(r"\.note-heading h1\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(date_heading)
        self.assertIn("white-space: nowrap", date_heading.group(1))
        self.assertRegex(date_heading.group(1), r"font-size: clamp\(24px, 2\.5vw, 28px\)")
        completion_rule = re.search(
            r"\.task-item\.is-complete \.task-label\s*\{([^}]*)\}", self.css
        )
        self.assertIsNotNone(completion_rule)
        self.assertIn("text-decoration: line-through", completion_rule.group(1))
        self.assertIn("@media (max-width: 1000px)", self.css)
        self.assertIn("@media (max-width: 720px)", self.css)

    def test_page_loads_assets_and_renders_named_checklists(self) -> None:
        assets = {
            node["attributes"].get("href") or node["attributes"].get("src")
            for node in self.parser.nodes
        }
        self.assertIn("/styles.css", assets)
        self.assertIn("/daily.js", assets)
        self.assertTrue((STATIC_DIR / "styles.css").is_file())
        self.assertTrue((STATIC_DIR / "daily.js").is_file())
        self.assertIn('card.className = "list-card"', self.js)
        self.assertIn("listTitle.textContent = item.title", self.js)
        self.assertIn('checkbox.type = "checkbox"', self.js)
        self.assertIn("taskRow.append(checkbox, label, removeButton)", self.js)

    def test_list_headings_toggle_contents_with_accessible_state(self) -> None:
        self.assertIn("const collapsedLists = new WeakSet()", self.js)
        self.assertIn('setAttribute("aria-expanded", String(isExpanded))', self.js)
        self.assertIn('setAttribute("aria-controls", `list-content-${listIndex}`)', self.js)
        self.assertIn("listContent.hidden = !isExpanded", self.js)
        self.assertIn("collapsedLists.add(item)", self.js)
        self.assertIn("collapsedLists.delete(item)", self.js)
        self.assertNotIn("note-subtitle", self.html)
        self.assertNotIn("YOUR SPACE TO RESET", self.html)

    def test_lists_and_tasks_have_separate_delete_controls(self) -> None:
        self.assertIn('removeListButton.textContent = "Delete"', self.js)
        self.assertIn("lists.splice(listIndex, 1)", self.js)
        self.assertIn('removeButton.textContent = "Remove"', self.js)
        self.assertIn("lists[listIndex].tasks.splice(taskIndex, 1)", self.js)
        remove_rule = re.search(r"\.remove-task\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(remove_rule)
        self.assertNotIn("opacity: 0", remove_rule.group(1))


if __name__ == "__main__":
    unittest.main()

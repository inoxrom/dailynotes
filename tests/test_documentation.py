import ast
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class AppFunctionDocumentationTests(unittest.TestCase):
    def test_every_app_function_has_a_docstring_with_an_example(self) -> None:
        module = ast.parse(APP_PATH.read_text(encoding="utf-8"))
        functions = [
            node for node in ast.walk(module)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        self.assertTrue(functions)
        for function in functions:
            with self.subTest(function=function.name):
                docstring = ast.get_docstring(function)
                self.assertIsNotNone(docstring)
                self.assertIn("Example:", docstring)


if __name__ == "__main__":
    unittest.main()

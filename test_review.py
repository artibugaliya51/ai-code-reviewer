"""review.py ke tests. Gemini ka jawab naqli hai, asli API call nahi hoti.

Use: python -m unittest -v test_review
"""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import review

CODE = "def add(a, b):\n    return a - b\n"


def make_answer(line):
    issue = {"line": line, "severity": "high", "problem": "Ghata raha hai", "fix": "a + b"}
    return json.dumps({"issues": [issue]})


class ReviewTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "code.py")

        # Asli client aur asli .env ki jagah naqli cheezein.
        for patcher in (
            mock.patch("review.load_dotenv"),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "naqli-key"}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch("review.genai.Client")
        self.client = patcher.start()
        self.addCleanup(patcher.stop)
        self.create = self.client.return_value.interactions.create

    def run_review(self, code=CODE, answer=""):
        """review.py chalata hai. code=None ho to file banti hi nahi."""
        if code is not None:
            with open(self.path, "w", encoding="utf-8") as file:
                file.write(code)
        self.create.return_value.output_text = answer
        output = io.StringIO()
        with mock.patch("sys.argv", ["review.py", self.path]):
            with contextlib.redirect_stdout(output):
                review.main()
        return output.getvalue()

    def test_sahi_jawab(self):
        output = self.run_review(answer=make_answer(2))
        self.assertIn("1 issue mile", output)
        self.assertIn("Line 2 [high]: return a - b", output)
        self.assertIn("Ghata raha hai", output)

        sent = self.create.call_args.kwargs
        self.assertIn("2:     return a - b", sent["input"])
        self.assertIs(sent["store"], False)

    def test_galat_json(self):
        # sys.exit(text) text ko stderr par likhta hai aur exit code 1 deta hai.
        with self.assertRaisesRegex(SystemExit, "sahi JSON nahi hai"):
            self.run_review(answer="yeh JSON nahi hai")

    def test_line_file_ke_bahar(self):
        output = self.run_review(answer=make_answer(999))
        self.assertIn("Line 999 [high]: (chetavni: yeh line file me hai hi nahi)", output)

    def test_file_nahi_mili(self):
        with self.assertRaisesRegex(SystemExit, "file nahi mili"):
            self.run_review(code=None)
        self.client.assert_not_called()

    def test_khaali_file(self):
        with self.assertRaisesRegex(SystemExit, "file khaali hai"):
            self.run_review(code="")
        self.client.assert_not_called()


if __name__ == "__main__":
    unittest.main()

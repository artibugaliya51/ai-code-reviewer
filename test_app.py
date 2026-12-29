"""app.py ke tests. Gemini ka jawab naqli hai, asli API call nahi hoti.

Use: python -m unittest -v
"""

import json
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from app import MAX_CODE_CHARS, app

KEY = "naqli-key"
CODE = "def add(a, b):\n    return a - b\n"
ISSUE = {"line": 2, "severity": "high", "problem": "Ghata raha hai", "fix": "a + b"}


class AppTest(unittest.TestCase):
    def setUp(self):
        for patcher in (
            mock.patch("review.load_dotenv"),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": KEY}, clear=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch("review.genai.Client")
        self.create = patcher.start().return_value.interactions.create
        self.addCleanup(patcher.stop)
        self.http = TestClient(app)

    def post(self, code=CODE):
        return self.http.post("/review", json={"filename": "code.py", "code": code})

    def set_issues(self, *issues):
        self.create.return_value.output_text = json.dumps({"issues": issues})

    def test_health(self):
        response = self.http.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_sahi_review(self):
        self.set_issues(ISSUE)
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"filename": "code.py", "issues": [ISSUE]})

    def test_line_file_ke_bahar(self):
        self.set_issues({**ISSUE, "line": 999})
        self.assertIsNone(self.post().json()["issues"][0]["line"])

    def test_khaali_code(self):
        for code in ("", "  \n\n"):
            with self.subTest(code=code):
                self.assertEqual(self.post(code).status_code, 422)
        self.create.assert_not_called()

    def test_bahut_bada_code(self):
        self.assertEqual(self.post("x" * (MAX_CODE_CHARS + 1)).status_code, 422)
        self.create.assert_not_called()

        self.set_issues()
        self.assertEqual(self.post("x" * MAX_CODE_CHARS).status_code, 200)

    def test_gemini_fail(self):
        self.create.side_effect = RuntimeError(f"andar ka error, key={KEY}")
        with self.assertLogs("uvicorn.error") as logs:
            response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertIn("Gemini se sahi jawab nahi mila", response.json()["detail"])
        self.assertNotIn("andar ka error", response.text)
        self.assertNotIn(KEY, response.text + str(logs.output))

        # Galti ke baad bhi server chalta rehna chahiye.
        self.assertEqual(self.http.get("/health").status_code, 200)

    def test_gemini_galat_json(self):
        self.create.return_value.output_text = "yeh JSON nahi hai"
        with self.assertLogs("uvicorn.error"):
            self.assertEqual(self.post().status_code, 502)

    def test_key_nahi_hai(self):
        del os.environ["GEMINI_API_KEY"]
        with self.assertLogs("uvicorn.error"):
            response = self.post()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Server me API key set nahi hai."})


if __name__ == "__main__":
    unittest.main()

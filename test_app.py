"""app.py ke tests. Gemini aur database dono naqli hain.

Use: python -m unittest -v
"""

import json
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from app import MAX_CODE_CHARS, app
from db import DatabaseError

KEY = "naqli-key"
CODE = "def add(a, b):\n    return a - b\n"
SAVED = {
    "id": 7,
    "filename": "code.py",
    "model": "naqli-model",
    "created_at": "2026-12-30T10:00:00Z",
}
ISSUE = {"line": 2, "severity": "high", "problem": "Ghata raha hai", "fix": "a + b"}


class AppTest(unittest.TestCase):
    def setUp(self):
        for patcher in (
            mock.patch("review.load_dotenv"),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": KEY, "GEMINI_MODEL": "naqli-model"}, clear=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch("review.genai.Client")
        self.create = patcher.start().return_value.interactions.create
        self.addCleanup(patcher.stop)
        patcher = mock.patch("app.db", autospec=True)
        self.db = patcher.start()
        self.addCleanup(patcher.stop)
        self.db.save_review.return_value = 7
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
        self.assertEqual(response.json(), {"id": 7, "filename": "code.py", "issues": [ISSUE]})
        # Poora call yahi hai, yaani code database ko nahi jata.
        self.db.save_review.assert_called_once_with("code.py", "naqli-model", [ISSUE])

    def test_line_file_ke_bahar(self):
        self.set_issues({**ISSUE, "line": 999})
        self.assertIsNone(self.post().json()["issues"][0]["line"])
        self.assertIsNone(self.db.save_review.call_args.args[2][0]["line"])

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

        self.db.save_review.assert_not_called()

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

    def test_filename_me_nul(self):
        response = self.http.post("/review", json={"filename": "a\x00.py", "code": CODE})
        self.assertEqual(response.status_code, 422)
        self.create.assert_not_called()

    def test_reviews_list(self):
        self.db.list_reviews.return_value = [SAVED]
        response = self.http.get("/reviews")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [SAVED])
        self.db.list_reviews.assert_called_once_with(20)

    def test_reviews_limit(self):
        self.db.list_reviews.return_value = []
        for limit, status in ((1, 200), (100, 200), (0, 422), (101, 422)):
            with self.subTest(limit=limit):
                response = self.http.get(f"/reviews?limit={limit}")
                self.assertEqual(response.status_code, status)

    def test_ek_review(self):
        self.db.get_review.return_value = {**SAVED, "issues": [ISSUE]}
        response = self.http.get("/reviews/7")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {**SAVED, "issues": [ISSUE]})

    def test_review_nahi_mila(self):
        self.db.get_review.return_value = None
        self.assertEqual(self.http.get("/reviews/999").status_code, 404)

    def test_database_fail(self):
        self.set_issues(ISSUE)
        error = DatabaseError("OperationalError, code None")
        self.db.save_review.side_effect = error
        self.db.list_reviews.side_effect = error
        self.db.get_review.side_effect = error
        for call in (
            self.post,
            lambda: self.http.get("/reviews"),
            lambda: self.http.get("/reviews/7"),
        ):
            with self.assertLogs("uvicorn.error"):
                response = call()
            self.assertEqual(response.status_code, 503)
            self.assertEqual(
                response.json(), {"detail": "Database abhi uplabdh nahi hai."}
            )


if __name__ == "__main__":
    unittest.main()

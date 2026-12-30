"""db.py ke tests. Connection naqli hai, asli database nahi chhua jata.

Use: python -m unittest -v
"""

import os
import unittest
from unittest import mock

import psycopg

import db

URL = "postgresql://user:gupt-password@example.invalid/db"
ISSUE = {"line": None, "severity": "low", "problem": "p'; DROP TABLE x", "fix": "f"}


class DbTest(unittest.TestCase):
    def setUp(self):
        for patcher in (
            mock.patch("db.load_dotenv"),
            mock.patch.dict(os.environ, {"DATABASE_URL": URL}, clear=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch("db.psycopg.connect")
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        # Asli connection ki tarah: "with" error ko dabata nahi hai.
        self.context = self.connect.return_value
        self.context.__exit__.return_value = False
        self.conn = self.context.__enter__.return_value
        self.conn.cursor.return_value.__exit__.return_value = False
        self.cur = self.conn.cursor.return_value.__enter__.return_value

    def test_save_ek_transaction_me(self):
        self.cur.fetchone.return_value = {"id": 5}
        self.assertEqual(db.save_review("a.py", "m", [ISSUE]), 5)

        self.connect.assert_called_once()
        self.assertEqual(self.connect.call_args.kwargs["connect_timeout"], 10)
        # Values SQL ke text me nahi, parameters me jani chahiye.
        self.assertEqual(self.cur.execute.call_args.args[1], ("a.py", "m"))
        sql, rows = self.cur.executemany.call_args.args
        self.assertNotIn("DROP", sql)
        self.assertEqual(rows, [(5, None, "low", ISSUE["problem"], "f")])

    def test_issue_fail_to_transaction_bhi_fail(self):
        self.cur.fetchone.return_value = {"id": 5}
        self.cur.executemany.side_effect = psycopg.errors.CheckViolation("x")
        with self.assertRaises(db.DatabaseError):
            db.save_review("a.py", "m", [ISSUE])
        # Connection ko error dikha, isliye psycopg rollback karega.
        self.assertIs(
            self.context.__exit__.call_args.args[0], psycopg.errors.CheckViolation
        )

    def test_list(self):
        self.conn.execute.return_value.fetchall.return_value = []
        self.assertEqual(db.list_reviews(20), [])
        sql, params = self.conn.execute.call_args.args
        self.assertIn("DESC LIMIT %s", sql)
        self.assertEqual(params, (20,))

    def test_get(self):
        result = self.conn.execute.return_value
        result.fetchone.return_value = {"id": 5}
        result.fetchall.return_value = [ISSUE]
        self.assertEqual(db.get_review(5), {"id": 5, "issues": [ISSUE]})

        result.fetchone.return_value = None
        self.assertIsNone(db.get_review(6))

    def test_error_me_password_nahi(self):
        self.connect.side_effect = psycopg.OperationalError(f"fail: {URL}")
        with self.assertRaises(db.DatabaseError) as caught:
            db.list_reviews(20)
        self.assertNotIn("gupt-password", str(caught.exception))
        self.assertNotIn("example.invalid", str(caught.exception))

    def test_url_nahi_hai(self):
        del os.environ["DATABASE_URL"]
        with self.assertRaises(db.DatabaseError):
            db.list_reviews(20)
        self.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()

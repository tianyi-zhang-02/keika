"""The model door's reports, taken in the door's own process (`keika.door.reports`) and kept once by their id."""

import json
import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from helpers import Store, run  # first: it finds keika, and keeps the suite out of the user's own directories
from test_budget import call
from test_usage import APP, door_call, export
from keika_meter import budget, panel_usage, store, usage

HERE = Path(__file__).resolve().parents[2]


def reported(report_id, at, **said):
    """One call as the door reports it, with its report's own id."""
    name, attrs = door_call(APP, "branch/a", "s1", **said)
    return export("keika-models", (name, {**attrs, "keika.report.id": report_id}), at=at)


class ReportsTest(Store):
    def test_a_report_given_twice_is_kept_once(self):
        store.switch(True)
        now = time.time()
        doc = reported("a" * 32, now - 5, cost=0.0, basis="local")
        self.assertEqual(usage.take(doc), 1)
        self.assertEqual(usage.take(doc), 0)  # sent again from the door's outbox
        status, _, _ = panel_usage.take_logs({"content-type": "application/json"}, json.dumps(doc).encode())
        self.assertEqual(status, 200)  # and posted to the address as well
        self.assertEqual(usage.take(reported("b" * 32, now - 4, cost=0.0, basis="local")), 1)
        self.assertEqual(store.summary(7, "change", APP)["total"]["calls"], 2)
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(sorted(row[0] for row in db.execute("SELECT report FROM event")), ["a" * 32, "b" * 32])

    def test_nothing_is_taken_while_usage_is_not_recorded_and_a_store_that_cannot_be_written_raises(self):
        doc = reported("c" * 32, time.time(), cost=0.0, basis="local")
        self.assertEqual(usage.take(doc), 0)  # off: declined, which is the person's word, and nothing is written
        self.assertFalse(store.database().exists())
        store.switch(True)
        with mock.patch.object(store, "connect", side_effect=sqlite3.OperationalError("database is locked")):
            with self.assertRaises(sqlite3.OperationalError):  # the door keeps the report and sends it again
                usage.take(doc)

    def test_a_store_of_schema_three_gains_the_column_and_its_rows_have_no_id(self):
        self.home.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(store.database())) as db, db:
            db.execute("CREATE TABLE event (id INTEGER PRIMARY KEY, at REAL NOT NULL, source TEXT NOT NULL, agent TEXT NOT NULL, session TEXT, project TEXT, kind TEXT NOT NULL, model TEXT, tool TEXT, ok INTEGER, duration_ms REAL, tokens_in INTEGER, tokens_out INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER, cost_usd REAL, path TEXT, change TEXT, cost_basis TEXT, asked_for TEXT)")
            db.execute("CREATE TABLE session (agent TEXT NOT NULL, session TEXT NOT NULL, project TEXT, first REAL NOT NULL, last REAL NOT NULL, PRIMARY KEY (agent, session))")
            for _ in range(2):
                db.execute("INSERT INTO event (at, source, agent, session, project, kind, model, tokens_in, tokens_out) VALUES (?, 'otlp', 'keika-models', 's1', ?, 'call', 'm', 1, 1)", (time.time() - 60, APP))
            db.execute("PRAGMA user_version=3")
        store.switch(True)
        self.assertEqual(usage.take(reported("d" * 32, time.time() - 5)), 1)
        self.assertEqual(store.summary(7, "project", APP)["total"]["calls"], 3)  # the two old rows, which had no id, both stay
        with closing(sqlite3.connect(store.database())) as db, db:
            self.assertEqual(([row[1] for row in db.execute("PRAGMA table_info(event)")], db.execute("PRAGMA user_version").fetchone()[0]), (["id", *store.FIELDS], store.SCHEMA))
            self.assertIn("event_report", [row[1] for row in db.execute("PRAGMA index_list(event)")])

    def test_the_budget_trusts_its_own_receiver_in_the_door(self):
        store.switch(True)
        budget.set_limits(day=100.0)
        here = {"to": None, "arriving": None, "receivers": {"usage": True}}
        self.assertIsNone(budget.hold(call(reporting=here)))  # no address, and the reports land all the same
        self.assertIsNone(budget.hold(call(reporting={"to": None, "arriving": None, "receivers": {"usage": None}})))  # before the first report
        failed = budget.hold(call(reporting={"to": "http://127.0.0.1:8765/v1/logs", "arriving": True, "receivers": {"usage": False}}))
        self.assertEqual(failed["rule"], "unreported")
        self.assertIn("could not be written to the record", failed["sentence"])
        self.assertEqual(budget.hold(call(reporting={"to": None, "arriving": None, "receivers": {}}))["rule"], "unreported")  # no receiver of this package: the address is all

    def test_the_receiver_is_declared_where_the_door_looks(self):
        from keika.extensions import BUILTINS
        text = repr(BUILTINS)
        self.assertNotIn("keika.door.reports", BUILTINS)  # no model gateway is shipped
        self.assertEqual(budget.RECEIVER, "usage")  # the name the hold looks for among the door's receivers


if __name__ == "__main__":
    unittest.main()

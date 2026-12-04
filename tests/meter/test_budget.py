"""A budget: limits in dollars at which the model door holds a call, asked of Meter through `keika.door.holds`."""

import json
import time
import unittest
from pathlib import Path

from helpers import Store, run, well_nested  # first: it finds keika, and keeps the suite out of the user's own directories
from test_usage import APP, DOOR, door_call, export
from keika_meter import budget, otlp, panel_usage, store, usage, window

OTHER = "/src/other"
PRICE = {"input": 3.0, "output": 15.0, "cached": None}
REPORTING = {"to": "http://127.0.0.1:8765/v1/logs", "arriving": True}


def call(project=APP, change="branch/a", here=False, price=PRICE, reporting=REPORTING, model="big-1"):
    """A call as the model door shows it to a hold, before it is sent on."""
    return {"at": time.time(), "operation": "chat", "path": "chat/completions", "provider": "outside", "asked": f"outside/{model}", "model": model,
            "here": here, "price": price, "project": project, "change": change, "session": "s1", "reporting": reporting}


def held_event(project=APP, change="branch/a", asked="outside/big-1"):
    """A held call as the model door reports it: `keika.door.held`, no `gen_ai.operation.name`."""
    attrs = {"event.name": "keika.door.held", "keika.operation": "chat", "gen_ai.provider.name": "outside", "gen_ai.request.model": asked, "keika.held.by": "budget",
             "keika.held.rule": "day", "keika.held.status": 402, "keika.project": project, "keika.change": change, "gen_ai.conversation.id": "s1"}
    return "keika.door.held", attrs


class Budget(Store):
    def keep(self, *calls, at=None):
        at = time.time() - 5 if at is None else at
        return store.record(otlp.events(export("keika-models", *calls, at=at), at)[0])

    def spend(self, dollars, project=APP, change="branch/a"):
        """A call through the door to a source's model with a declared price, a moment ago."""
        self.keep(door_call(project, change, "s1", model="big-1", asked="outside/big-1", cost=dollars, basis="declared"))


class LimitsTest(Budget):
    def test_limits_are_kept_beside_the_switch_and_read_back(self):
        store.switch(True)
        self.assertFalse(budget.is_set())
        budget.set_limits(day=5.0, change=1.0)
        budget.set_limits(day=2.0, project=APP)
        self.assertEqual(budget.limits(), {"day": 5.0, "change": 1.0, "projects": {APP: {"day": 2.0, "change": None}}})
        self.assertTrue(store.recording())  # the switch is untouched
        budget.turn_off(("day",))
        budget.turn_off(project=APP)
        self.assertEqual(budget.limits(), {"day": None, "change": 1.0, "projects": {}})
        budget.turn_off()
        self.assertFalse(budget.is_set())
        self.assertNotIn("budget", store.settings())  # nothing left behind
        self.assertEqual(budget.dollars("$0.50"), 0.5)
        for given in ("five", "-1", "inf"):
            with self.assertRaises(budget.BudgetError):
                budget.dollars(given)
        with self.assertRaises(budget.BudgetError):
            budget.set_limits()

    def test_a_project_limit_applies_to_its_calls_and_no_others(self):
        budget.set_limits(day=1.0)
        budget.set_limits(change=0.5, project=APP)
        self.assertEqual(budget.applying(APP), [("day", 1.0, None), ("change", 0.5, APP)])
        self.assertEqual(budget.applying(OTHER), [("day", 1.0, None)])
        self.assertEqual(budget.applying(None), [("day", 1.0, None)])


class HoldTest(Budget):
    def setUp(self):
        super().setUp()
        store.switch(True)

    def test_nothing_is_held_without_a_budget(self):
        self.spend(100.0)
        self.assertIsNone(budget.hold(call()))
        self.assertIsNone(budget.hold(call(price=None, reporting={"to": None, "arriving": None})))

    def test_a_day_held_once_reached_and_passed_under(self):
        budget.set_limits(day=0.05)
        self.spend(0.02)
        self.assertIsNone(budget.hold(call()))  # under the limit: sent on
        self.spend(0.04)
        said = budget.hold(call())
        self.assertEqual((said["then"], said["rule"], said["status"]), ("hold", "day", 402))
        self.assertIn("the limit of $0.05 a day on this machine is reached: $0.06 spent since midnight", said["sentence"])
        self.assertIsNone(budget.hold(call(here=True)))  # a model served on this machine costs nothing, and is never held

    def test_yesterdays_spending_is_not_todays(self):
        budget.set_limits(day=0.05)
        self.keep(door_call(APP, "branch/a", "s1", cost=1.0, basis="declared"), at=store.midnight() - 60)
        self.assertIsNone(budget.hold(call()))

    def test_a_change_is_held_by_what_it_cost_and_a_call_naming_none_is_not(self):
        budget.set_limits(change=0.5)
        self.spend(0.6, change="branch/a")
        said = budget.hold(call(change="branch/a"))
        self.assertEqual(said["rule"], "change")
        self.assertIn("`branch/a` has cost $0.60", said["sentence"])
        self.assertIsNone(budget.hold(call(change="branch/b")))
        self.assertIsNone(budget.hold(call(change=None)))  # no change named: no change's limit to keep
        self.assertIsNone(budget.hold(call(project=OTHER, change="branch/a")))  # another project's branch/a is another change

    def test_a_projects_day(self):
        budget.set_limits(day=0.1, project=APP)
        self.spend(0.2, project=APP)
        self.assertEqual(budget.hold(call(project=APP))["rule"], "project-day")
        self.assertIsNone(budget.hold(call(project=OTHER)))
        self.assertIsNone(budget.hold(call(project=None)))

    def test_what_cannot_be_kept_to_a_limit_is_held(self):
        budget.set_limits(day=100.0)
        unpriced = budget.hold(call(price=None))
        self.assertEqual(unpriced["rule"], "unpriced")
        self.assertIn("no price is declared for `outside/big-1`", unpriced["sentence"])
        self.assertIn("keika models price outside/big-1 IN OUT", unpriced["sentence"])
        self.assertEqual(budget.hold(call(reporting={"to": None, "arriving": None}))["rule"], "unreported")
        self.assertEqual(budget.hold(call(reporting={"to": "http://127.0.0.1:8765/v1/logs", "arriving": False}))["rule"], "unreported")
        self.assertIsNone(budget.hold(call(reporting={"to": "http://127.0.0.1:8765/v1/logs", "arriving": None})))  # before the first report: nothing known against it
        store.switch(False)
        self.assertEqual(budget.hold(call())["rule"], "unrecorded")
        self.assertIsNone(budget.hold(call(here=True, price=None)))  # still: served here costs nothing


class HeldCountedTest(Budget):
    def test_a_held_call_is_counted_apart_from_errors_and_answered_by_no_model(self):
        store.switch(True)
        self.keep(door_call(APP, "branch/a", "s1", model="big-1", asked="outside/big-1", cost=0.01, basis="declared"))
        self.keep(held_event(), held_event())
        found, passed = otlp.events(export("keika-models", held_event()), time.time())
        self.assertEqual((passed, found[0]["kind"], found[0]["model"], found[0]["asked_for"], found[0]["change"]), (0, "held", None, "outside/big-1", "branch/a"))
        doc = usage.worded(store.summary(7, "change", APP))
        (row,) = doc["rows"]
        self.assertEqual((row["calls"], row["errors"], row["held"]), (1, 0, 2))
        (run_,) = row["runs"]
        self.assertEqual([(m["model"], m["calls"]) for m in run_["models"]], [("big-1", 1)])  # a held call was answered by no model
        by_model = store.summary(7, "model", APP)
        self.assertEqual(([r["key"] for r in by_model["rows"]], by_model["total"]["held"]), (["big-1"], 2))
        self.assertIn("2 held", usage.changes(doc))


class ReadingTest(Budget):
    def test_where_each_limit_stands(self):
        store.switch(True)
        self.assertEqual((budget.reading()["set"], budget.reading()["readings"]), (False, []))
        self.assertIn("No budget is set", budget.text(budget.reading()))
        budget.set_limits(day=1.0, change=0.5)
        budget.set_limits(day=0.1, project=OTHER)
        self.spend(0.85, change="branch/a")
        self.spend(0.05, change="branch/b")
        self.keep(held_event())
        doc = budget.reading(APP)
        self.assertEqual([(r["rule"], r["project"], round(r["spent"], 2), r["state"]) for r in doc["readings"]], [("day", None, 0.9, "near"), ("change", None, 0.85, "over")])  # another project's limits are not this one's
        self.assertEqual((doc["readings"][1]["change"], doc["held_today"]), ("branch/a", 1))
        self.assertEqual(len(budget.reading()["readings"]), 3)
        text = budget.text(doc)
        self.assertIn("| $1.00 a day | this machine, every project | $0.90 since ", text)
        self.assertIn("| $0.50 a change | each change | $0.85 on `branch/a`, the most (170%) | $0.00 | over |", text)
        self.assertIn("1 call held today.", text)
        self.assertIn("never holds a call to it", text)

    def test_the_title_bar_says_the_day_near_or_reached(self):
        store.switch(True)
        self.spend(0.85)
        self.assertEqual(window.reading()["state"], "ok")
        budget.set_limits(day=10.0)
        under = usage.today()
        self.assertTrue(under["text"].startswith("today: ") and "of $10" not in under["text"])  # under: the tokens and the cost, as before
        self.assertIn("budget: $10.00 a day on this machine, $0.85 spent (under)", under["title"])
        budget.set_limits(day=1.0)
        self.assertEqual((usage.today()["text"], window.reading()["state"]), ("today: $0.85 of $1.00 a day (85%)", "warn"))
        self.spend(0.2)
        self.keep(held_event())
        over = usage.today()
        self.assertEqual(over["text"], "today: $1.05 of $1.00 a day, calls held")
        self.assertIn("1 call held by the budget", over["title"])
        self.assertEqual((window.reading()["label"], window.reading()["state"]), ("today: $1.05 of $1.00 a day, calls held", "warn"))

    def test_the_page_says_the_budget(self):
        store.switch(True)
        self.spend(0.85)
        budget.set_limits(day=1.0)
        page = panel_usage.section(panel_usage.data(Path(APP), {}))
        self.assertIn("Budget: $0.85 of $1.00 today on this machine (near)", page)
        self.assertIn("0 calls held today by the model door", page)
        self.assertTrue(well_nested(page))
        budget.turn_off()
        self.assertNotIn("Budget:", panel_usage.section(panel_usage.data(Path(APP), {})))


class CommandTest(Budget):
    def test_set_show_and_off(self):
        store.switch(True)
        code, text, err = run("usage", "budget", "set", "--day", "5", "--change", "1")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("| $5.00 a day | this machine, every project |", text)
        project = self.home / "app"
        project.mkdir()
        self.assertEqual(run("usage", "budget", "set", "--day", "2", "--project", str(project))[0], 0)
        doc = json.loads(run("usage", "budget", "--format", "json")[1])
        self.assertEqual((doc["kind"], doc["set"], doc["limits"]["day"], doc["limits"]["projects"][str(project)]["day"], doc["unpriced"]), ("usage-budget", True, 5.0, 2.0, "hold"))
        self.assertEqual(run("usage", "budget", "off", "--day")[0], 0)
        self.assertEqual(budget.limits()["day"], None)
        self.assertEqual(run("usage", "budget", "set", "--day", "lots"), (2, "", "keika: `lots` is not a sum of dollars: a limit is a number such as 5 or 0.50\n"))
        self.assertEqual(run("usage", "budget", "set")[2], "keika: say which limit: --day DOLLARS, --change DOLLARS, or both\n")
        run("usage", "budget", "off")
        run("usage", "budget", "off", "--project", str(project))
        self.assertIn("No budget is set", run("usage", "budget")[1])


if __name__ == "__main__":
    unittest.main()

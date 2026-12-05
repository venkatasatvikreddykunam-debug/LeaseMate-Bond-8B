import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from coordinator import Coordinator, validate_plan
from engine import Store, clean_prompt, validate_scout, validate_trace
import services


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(self.temp.name)
        self.bond = Coordinator(self.store, {"parameter_count": 8030261312})

    def tearDown(self):
        self.store.db.close()
        self.temp.cleanup()

    def test_chat_memory_persists_and_is_private(self):
        self.bond.run("alice", "hello")
        self.assertEqual(len(self.store.load("alice")["history"]), 2)
        self.assertEqual(self.bond.context("bob")["recent_conversation"], [])
        other = Store(self.temp.name)
        self.assertEqual(len(other.load("alice")["history"]), 2)
        other.db.close()

    def test_followup_plan_receives_private_history_and_evidence(self):
        self.bond.run("alice", "/demo")
        self.store.remember("alice", "The studio is too much", "L3 is over budget.")
        with patch("services.bond_call", return_value={"actions": [], "reply": "The studio exceeds your budget."}) as call:
            result = self.bond.run("alice", "Why that one?")
        self.assertIn("studio", result)
        payload = call.call_args.args[1]
        self.assertIn("studio", str(payload["recent_conversation"]))
        self.assertEqual(len(payload["stored_evidence"]), 3)

    def test_memory_bound_and_forget_preserves_case(self):
        self.bond.run("alice", "/demo")
        for i in range(20):
            self.store.remember("alice", "x" * 4000, "y" * 5000)
        history = self.store.load("alice")["history"]
        self.assertEqual(len(history), 12)
        self.assertLessEqual(len(history[0]["content"]), 2000)
        self.bond.run("alice", "/forget")
        case = self.store.load("alice")
        self.assertEqual(case["history"], [])
        self.assertEqual(len(case["listings"]), 3)

    def test_test_prompts_and_greeting_need_no_provider(self):
        with patch("services.bond_call", side_effect=AssertionError("must not call model")):
            self.assertIn("city", self.bond.run("alice", "hi"))
            self.assertIn("one message at a time", self.bond.run("alice", "/tests"))

    def test_explicit_no_rerun_overrides_model(self):
        proposed = {"actions": [{"tool": x, "arguments": {}} for x in
            ["scout", "trace", "search_listings", "compare_listings"]], "reply": ""}
        with patch("services.bond_call", return_value=proposed):
            plan = self.bond.plan("alice", "Budget is $1100, without searching or rerunning photo or lease review.")
        self.assertEqual([x["tool"] for x in plan["actions"]], ["compare_listings"])

    def test_demo_executes_filters(self):
        text = self.bond.run("alice", "/demo")
        self.assertIn("Excluded L3: Over budget", text)
        self.assertIn("FICTIONAL", text)

    def test_preference_json_with_attachment_footer(self):
        self.bond.run("alice", '/prefs {"max_rent":1400}\nAttachment information supplied by chat')
        self.assertEqual(self.store.load("alice")["preferences"]["max_rent"], 1400)

    def test_other_people_do_not_share_state(self):
        self.bond.run("alice:chat1", "/demo")
        self.assertEqual(self.store.load("bob:chat1")["listings"], {})
        self.assertEqual(self.store.load("alice:chat2")["listings"], {})

    def test_state_survives_process_reopen(self):
        self.store.set_preferences("alice", {"max_rent": 1400})
        other = Store(self.temp.name)
        self.assertEqual(other.load("alice")["preferences"]["max_rent"], 1400)
        other.db.close()

    def test_database_worker_thread(self):
        errors = []
        def worker():
            try:
                self.store.add_listing("alice", "room", "San Jose", 1000)
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=worker)
        t.start(); t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.store.load("alice")["listings"]), 1)

    def test_unknown_does_not_become_pass_or_exclusion(self):
        self.bond.run("alice", "/demo")
        self.store.set_preferences("alice", {"visual": [{"text": "wide windows", "importance": "required"}]})
        result = self.store.compare("alice")
        self.assertEqual(len(result["shortlist"]), 2)
        self.assertTrue(all(x["checks"][0]["status"] == "unknown" for x in result["shortlist"]))

    def test_preference_changes_make_old_report_irrelevant(self):
        self.store.add_listing("alice", "room", "San Jose", 1000)
        _, listing = self.store.listing("alice")
        listing["scout"] = [{"criterion": "wide windows", "status": "met", "photo_ids": ["P1"], "observation": "wide-looking", "uncertainty": "no measurements"}]
        self.store.update_listing("alice", listing)
        self.store.set_preferences("alice", {"visual": [{"text": "large desk", "importance": "required"}]})
        self.assertEqual(self.store.compare("alice")["shortlist"][0]["checks"][0]["status"], "unknown")

    def test_conflicting_lease_evidence_is_unknown(self):
        self.store.add_listing("alice", "room", "San Jose", 1000)
        _, listing = self.store.listing("alice")
        listing["trace"] = [{"criterion": "pets allowed", "status": "met"}, {"criterion": "pets allowed", "status": "not_met"}]
        self.store.update_listing("alice", listing)
        self.store.set_preferences("alice", {"lease": [{"text": "pets allowed", "importance": "required"}]})
        check = self.store.compare("alice")["shortlist"][0]["checks"][0]
        self.assertTrue(check["conflict"])
        self.assertEqual(check["status"], "unknown")

    def test_required_failure_excludes(self):
        self.store.add_listing("alice", "room", "San Jose", 1000)
        _, listing = self.store.listing("alice")
        listing["scout"] = [{"criterion": "wide windows", "status": "not_met"}]
        self.store.update_listing("alice", listing)
        self.store.set_preferences("alice", {"visual": [{"text": "wide windows", "importance": "required"}]})
        self.assertEqual(len(self.store.compare("alice")["excluded"]), 1)

    def test_budget_validation_is_atomic(self):
        with self.assertRaises(ValueError):
            self.store.set_preferences("alice", {"city": "Changed", "max_rent": float("nan")})
        self.assertEqual(self.store.load("alice")["preferences"]["city"], "San Jose")

    def test_quote_validation_rejects_fabricated_page(self):
        criterion = [{"text": "consent", "importance": "preferred"}]
        report = {"findings": [{"criterion": "consent", "status": "met", "page": 99, "quote": "Landlord consent is required.", "interpretation": "Consent needed"}]}
        accepted, rejected = validate_trace(report, [{"page": 1, "text": "Landlord consent is required."}], criterion)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)

    def test_quote_validation_preserves_real_evidence(self):
        criterion = [{"text": "consent", "importance": "preferred"}]
        report = {"findings": [{"criterion": "consent", "status": "met", "page": 1, "quote": "Landlord consent is required.", "interpretation": "Consent needed"}]}
        accepted, rejected = validate_trace(report, [{"page": 1, "text": "Landlord  consent is\nrequired."}], criterion)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(rejected, [])

    def test_scout_cannot_reference_missing_photo(self):
        report = {"findings": [{"criterion": "wide windows", "status": "met", "photo_ids": ["invented"], "observation": "wide", "uncertainty": "unknown scale"}]}
        with self.assertRaises(ValueError):
            validate_scout(report, {"P1"}, [{"text": "wide windows"}])

    def test_tool_allowlist(self):
        with self.assertRaises(ValueError):
            validate_plan({"actions": [{"tool": "run_shell", "arguments": {"command": "bad"}}]})
        with self.assertRaises(ValueError):
            self.bond.execute("alice", "get_status", {"owner": "bob"})

    def test_mentions_are_removed(self):
        self.assertEqual(clean_prompt("<@agent1example> /compare", "agent1example"), "/compare")

    def test_no_search_without_provider_search_evidence(self):
        fake = type("Response", (), {"raise_for_status": lambda self: None, "json": lambda self: {"output": []}})()
        with patch.dict("os.environ", {"ASI_ONE_API_KEY": "test"}), patch("services.requests.post", return_value=fake):
            with self.assertRaises(ValueError):
                services.discover_listings("San Jose")

    def test_loopback_download_is_rejected(self):
        with self.assertRaises(ValueError):
            services.check_public_url("https://127.0.0.1/secret")

    def test_search_text_links_remain_unverified_leads(self):
        result = {"output": [{"content": [{"annotations": [], "text": "A $500 house [source](https://example.com/listing)"}]}]}
        lead = services.extract_discovery_sources(result)[0]
        self.assertIn("unverified", lead["provenance"])
        self.assertNotIn("monthly_rent", lead)
        self.assertEqual(lead["url"], "https://example.com/listing")

    def test_search_without_links_has_no_fabricated_results(self):
        with self.assertRaises(ValueError):
            services.extract_discovery_sources({"output": [{"content": [{"text": "There are many nice rooms"}]}]})


if __name__ == "__main__":
    unittest.main(verbosity=2)

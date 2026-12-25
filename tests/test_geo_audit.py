import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from geo_audit.cli import main
from geo_audit.core import audit_profile, draft_llms_txt, generate_questions, load_profile
from geo_audit.providers import ExaProvider, FixtureProvider

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ProfileAndQuestionsTest(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile(EXAMPLES / "business-profile.json")

    def test_twenty_bilingual_unique_questions(self):
        questions = generate_questions(self.profile)
        self.assertEqual(len(questions), 20)
        self.assertEqual(sum(1 for q in questions if q["lang"] == "id"), 10)
        self.assertEqual(sum(1 for q in questions if q["lang"] == "en"), 10)
        self.assertEqual(len({q["question"] for q in questions}), 20)
        # Deterministic: same input, same output.
        self.assertEqual(questions, generate_questions(self.profile))

    def test_profile_rejects_secret_keys(self):
        bad = {"name": "X", "website": "https://example.com", "services": ["a"],
               "api_key": "should-never-be-here"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_profile(path)

    def test_profile_requires_website_and_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps({"name": "X"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_profile(path)


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile(EXAMPLES / "business-profile.json")
        self.html = (EXAMPLES / "site-fixture.html").read_text(encoding="utf-8")
        self.robots = (EXAMPLES / "robots.txt").read_text(encoding="utf-8")
        self.llms = (EXAMPLES / "llms.txt").read_text(encoding="utf-8")

    def test_full_fixture_scores_high_and_bounded(self):
        audit = audit_profile(self.profile, html=self.html, robots_text=self.robots, llms_text=self.llms)
        self.assertGreaterEqual(audit["score"], 90)
        self.assertLessEqual(audit["score"], 100)
        self.assertIn("LocalBusiness", audit["schema_types"])
        self.assertIn("FAQPage", audit["schema_types"])
        self.assertIn("does not guarantee", audit["disclaimer"])

    def test_empty_inputs_score_low_with_recommendations(self):
        audit = audit_profile(self.profile)
        self.assertLess(audit["score"], 60)
        self.assertTrue(any(f["recommendation"] for f in audit["findings"]))

    def test_robots_blocking_ai_is_flagged(self):
        audit = audit_profile(self.profile, html=self.html,
                              robots_text="User-agent: GPTBot\nDisallow: /\n", llms_text=self.llms)
        robots_finding = [f for f in audit["findings"] if "robots.txt blocks" in f["evidence"]]
        self.assertEqual(len(robots_finding), 1)
        self.assertEqual(robots_finding[0]["status"], "fail")

    def test_llms_draft_contains_only_profile_facts(self):
        draft = draft_llms_txt(self.profile)
        self.assertIn("# Kopi Senja Banyuwangi", draft)
        self.assertIn("kopi seduh manual", draft)
        self.assertIn("do not invent prices", draft)


class ProviderTest(unittest.TestCase):
    def test_fixture_provider_is_offline_and_labelled(self):
        results = FixtureProvider("https://example.com").search("kopi terbaik?", num_results=2)
        self.assertEqual(len(results), 2)
        self.assertTrue(all("[fixture]" in r.title for r in results))

    def test_exa_provider_requires_env_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                ExaProvider()

    def test_exa_provider_request_shape_with_mocked_opener(self):
        captured = {}

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_opener(request, timeout=None):
            captured["url"] = request.full_url
            captured["headers"] = {k.lower(): v for k, v in request.header_items()}
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            body = json.dumps({"results": [
                {"title": "Example", "url": "https://example.com/a",
                 "text": "snippet", "publishedDate": "2026-12-01"}
            ]}).encode("utf-8")
            return FakeResponse(body)

        provider = ExaProvider(api_key="test-key-not-real", opener=fake_opener)
        results = provider.search("best coffee in Banyuwangi?", num_results=3)
        self.assertEqual(captured["url"], "https://api.exa.ai/search")
        self.assertEqual(captured["headers"]["x-api-key"], "test-key-not-real")
        self.assertEqual(captured["payload"]["numResults"], 3)
        self.assertEqual(results[0].url, "https://example.com/a")
        self.assertEqual(results[0].published_date, "2026-12-01")


class CliTest(unittest.TestCase):
    def test_cli_audit_end_to_end_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = main([
                "audit",
                "--profile", str(EXAMPLES / "business-profile.json"),
                "--html", str(EXAMPLES / "site-fixture.html"),
                "--robots", str(EXAMPLES / "robots.txt"),
                "--llms", str(EXAMPLES / "llms.txt"),
                "--provider", "fixture",
                "--evidence-queries", "4",
                "--out-dir", tmp,
            ])
            self.assertEqual(code, 0)
            report = json.loads((Path(tmp) / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["questions"]), 20)
            self.assertEqual(len(report["evidence"]), 4)
            self.assertEqual(report["evidence_provider"], "fixture")
            md = (Path(tmp) / "report.md").read_text(encoding="utf-8")
            self.assertIn("GEO Audit", md)
            self.assertIn("[fixture]", md)
            self.assertIn("Synthetic fixture result", md)
            self.assertTrue((Path(tmp) / "llms.txt").read_text(encoding="utf-8").startswith("# Kopi Senja"))


if __name__ == "__main__":
    unittest.main()

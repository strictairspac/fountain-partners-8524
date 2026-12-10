from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter

from app.domain.contracts import POLICY, RECORDS, SCENARIO_QUERY
from app.domain.engine import evaluate
from app.domain.services import Job, matches
from app.domain.workflow import apply
from app.errors import BusinessError, Forbidden
from tests.support import CatalogCase, EDITOR, PUBLISHER, VIEWER

CONTEXT = {"actor": "demo-viewer", "role": "viewer", "generation": 1, "revision": 1}
DIRECT = ["DR-A", "DR-B", "DR-C", "DR-D"]


class CertificateTests(CatalogCase):
    def test_certificate_covers_completion_not_closing(self):
        # 四支直修队第 230 分钟完工、证书 240-243 到期；闭园顺延到 244 仍全部有资格。
        result = evaluate(SCENARIO_QUERY, RECORDS, POLICY, CONTEXT)
        ids = [item["id"] for item in result["items"]]
        for team in DIRECT:
            self.assertIn(team, ids)
        self.assertEqual(result["not_eligible"], {})

    def test_completion_at_exact_certificate_boundary_is_eligible(self):
        job = Job.parse(SCENARIO_QUERY)
        row = {"id": "EDGE", "kind": "team", "territories": ["park-a"], "repair": ["gasket"],
               "editions": ["jets-7"], "suspended": [], "earliest": 230, "available": 60,
               "committed": 0, "certificate_until": 240, "certificate": "FC-X", "revision": 1}
        result, reason = matches(row, job, POLICY)
        self.assertIsNone(reason)
        self.assertEqual(result[2] + job.minutes, 240)
        row["certificate_until"] = 239
        self.assertEqual(matches(row, job, POLICY)[1], "certificate")

    def test_direct_repair_ranks_above_earlier_fixture_team(self):
        result = evaluate(SCENARIO_QUERY, RECORDS, POLICY, CONTEXT)
        top = result["items"][0]
        self.assertTrue(top["id"].startswith("DR-"))
        self.assertEqual(top["match"], "direct")
        self.assertTrue(top["preferred"])
        self.assertFalse(top["needs_fixture_loan"])
        fixture = next(item for item in result["items"] if item["id"] == "FX-FIX")
        self.assertEqual(fixture["match"], "approved_fixture")
        self.assertTrue(fixture["needs_fixture_loan"])
        # 夹具队开池更早，但首选仍是免借的直修队。
        self.assertLess(fixture["begin_minute"], top["begin_minute"])
        self.assertEqual(fixture["fixture_model"], SCENARIO_QUERY["edition"])


class RevocationTests(CatalogCase):
    def operate(self, command, payload, key, actor=PUBLISHER):
        result = self.catalog.edit(actor, "operate",
                                   {"command": command, "expected_generation": self.generation,
                                    "payload": payload}, key)
        self.generation = result["generation"]
        return result

    def setUp(self):
        super().setUp()
        self.generation = self.seed()

    def test_revocation_blocks_new_dispatch_but_keeps_prior_dispatch(self):
        self.operate("dispatch_service",
                     {"team": "DR-B", "revision": 1, "job_id": "JOB-900",
                      "request": SCENARIO_QUERY}, "prior")
        self.operate("revoke_certificate",
                     {"team": "DR-B", "revision": 2, "reason": "年检不合格"}, "revoke")
        with self.assertRaisesRegex(BusinessError, "certificate_revoked"):
            self.operate("dispatch_service",
                         {"team": "DR-B", "revision": 3, "job_id": "JOB-901",
                          "request": SCENARIO_QUERY}, "after-revoke")
        result = self.catalog.search(VIEWER, SCENARIO_QUERY)
        self.assertNotIn("DR-B", [item["id"] for item in result["items"]])
        self.assertGreaterEqual(result["not_eligible"].get("certificate_revoked", 0), 1)

    def test_revocation_requires_reason_and_is_idempotent_state(self):
        with self.assertRaises(BusinessError):
            self.operate("revoke_certificate", {"team": "DR-C", "revision": 1}, "no-reason")
        self.operate("revoke_certificate", {"team": "DR-C", "revision": 1, "reason": "x"}, "once")
        with self.assertRaisesRegex(BusinessError, "已撤回"):
            self.operate("revoke_certificate",
                         {"team": "DR-C", "revision": 2, "reason": "y"}, "twice")

    def test_editor_cannot_revoke(self):
        with self.assertRaises(Forbidden):
            self.catalog.edit(EDITOR, "operate",
                              {"command": "revoke_certificate", "expected_generation": self.generation,
                               "payload": {"team": "DR-A", "revision": 1, "reason": "x"}}, "denied")

    def test_replayed_order_keeps_original_borrow_outcome(self):
        original_generation = self.generation
        payload = {"team": "FX-FIX", "revision": 1, "job_id": "JOB-77",
                   "request": SCENARIO_QUERY}
        first = self.catalog.edit(PUBLISHER, "operate",
                                  {"command": "dispatch_service",
                                   "expected_generation": original_generation, "payload": payload},
                                  "replay-key")
        self.generation = first["generation"]
        self.operate("revoke_certificate",
                     {"team": "DR-C", "revision": 1, "reason": "later"}, "later-revoke")
        self.assertNotEqual(self.generation, original_generation)
        # 旧单重试仍带首次的过期代次：幂等命中，读回原始借用结果而非报版本冲突。
        replay = self.catalog.edit(PUBLISHER, "operate",
                                   {"command": "dispatch_service",
                                    "expected_generation": original_generation, "payload": payload},
                                   "replay-key")
        self.assertEqual(replay, first)
        self.assertTrue(replay["response"]["needs_fixture_loan"])


class WarehouseTests(CatalogCase):
    def operate(self, command, payload, key, actor=PUBLISHER):
        result = self.catalog.edit(actor, "operate",
                                   {"command": command, "expected_generation": self.generation,
                                    "payload": payload}, key)
        self.generation = result["generation"]
        return result

    def setUp(self):
        super().setUp()
        self.generation = self.seed()

    def test_direct_dispatch_keeps_fixture_for_night_wash(self):
        dispatched = self.operate("dispatch_service",
                                  {"team": "DR-A", "revision": 1, "job_id": "JOB-1",
                                   "request": SCENARIO_QUERY}, "direct")
        self.assertFalse(dispatched["response"]["needs_fixture_loan"])
        with self.assertRaisesRegex(BusinessError, "留给夜洗"):
            self.operate("issue_fixture", {"team": "DR-A", "revision": 2, "job_id": "JOB-1"}, "loan")

    def test_warehouse_issues_by_receipt_model_then_runs_out(self):
        dispatched = self.operate("dispatch_service",
                                  {"team": "FX-FIX", "revision": 1, "job_id": "JOB-2",
                                   "request": SCENARIO_QUERY}, "fixture-dispatch")
        self.assertTrue(dispatched["response"]["needs_fixture_loan"])
        issued = self.operate("issue_fixture",
                              {"team": "FX-FIX", "revision": 2, "job_id": "JOB-2"}, "issue")
        self.assertEqual(issued["response"]["fixture_model"], "jets-7")
        self.assertEqual(issued["response"]["on_hand_after"], 0)
        with self.assertRaisesRegex(BusinessError, "无库存"):
            self.operate("issue_fixture", {"team": "FX-FIX", "revision": 2, "job_id": "JOB-2"}, "again")

    def test_issue_requires_matching_receipt_and_rejects_other_team(self):
        self.operate("dispatch_service",
                     {"team": "FX-FIX", "revision": 1, "job_id": "JOB-3",
                      "request": SCENARIO_QUERY}, "dispatch")
        with self.assertRaisesRegex(BusinessError, "回执"):
            self.operate("issue_fixture", {"team": "FT-BAS", "revision": 1, "job_id": "JOB-3"}, "wrong-team")
        with self.assertRaisesRegex(BusinessError, "回执不存在"):
            self.operate("issue_fixture", {"team": "FX-FIX", "revision": 2, "job_id": "JOB-NOPE"}, "no-receipt")


class SnapshotCacheTests(CatalogCase):
    def setUp(self):
        super().setUp()
        self.seed()

    def test_concurrent_queries_under_30ms_with_a_thousand_teams(self):
        events = [{"id": f"TM-{i:04d}", "sequence": 1, "record": {
            "id": f"TM-{i:04d}", "kind": "team", "territories": ["park-a", "park-b"],
            "repair": ["gasket"], "editions": ["jets-7"], "suspended": [],
            "earliest": 220, "available": 120, "committed": 0, "certificate_until": 900,
            "certificate": f"FC-{i}", "revision": 1}} for i in range(1000)]
        for offset in range(0, 1000, 200):
            self.catalog.edit(PUBLISHER, "ingest", {"events": events[offset:offset + 200]}, f"bulk-{offset}")
        self.catalog.edit(PUBLISHER, "publish",
                          {"expected_generation": 1, "revision": 1}, "thousand-publish")
        query = {"district": "park-a", "repair": "gasket", "edition": "jets-7",
                 "minutes": 45, "latest": 280}
        self.catalog.search(VIEWER, query)
        gate = Barrier(4)
        latencies = []

        def timed_search(_):
            gate.wait(timeout=5)
            start = perf_counter()
            result = self.catalog.search(VIEWER, query)
            latencies.append((perf_counter() - start) * 1000)
            return result

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(timed_search, range(16)))
        self.assertEqual(len(latencies), 16)
        self.assertLess(max(latencies), 30.0)

    def test_cache_invalidates_after_new_publication(self):
        first = self.catalog.search(VIEWER, SCENARIO_QUERY)
        self.assertIn("DR-A", [item["id"] for item in first["items"]])
        withdrawn = {"id": "DR-A", "sequence": 2, "withdrawn": True}
        self.catalog.edit(PUBLISHER, "ingest", {"events": [withdrawn]}, "withdraw-dr-a")
        republished = self.catalog.edit(PUBLISHER, "publish",
                                        {"expected_generation": first["generation"],
                                         "revision": 1}, "republish")
        after = self.catalog.search(VIEWER, SCENARIO_QUERY)
        self.assertEqual(after["generation"], republished["generation"])
        self.assertNotIn("DR-A", [item["id"] for item in after["items"]])

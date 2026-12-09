from unittest import TestCase

from app.domain.contracts import POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply

CONTEXT = {"actor": "demo-viewer", "role": "viewer", "generation": 1, "revision": 1}


class WorkflowTests(TestCase):
    def result(self, query, records=RECORDS, policy=POLICY):
        return evaluate(query, records, policy, CONTEXT)

    def test_live_change_recomputes_result(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 280}
        change = apply('suspend_district', {'team': 'FT-JET', 'revision': 1, 'territory': 'park-a', 'ticket': 'CITY-244'}, RECORDS, POLICY, CONTEXT)
        by_id = {row["id"]: row for row in RECORDS}
        for record in change.get("changes", []):
            if record.get("withdrawn"):
                by_id.pop(record["id"], None)
            else:
                by_id[record["id"]] = record
        before = self.result(query)["items"]
        after = self.result(query, list(by_id.values()), change.get("policy", POLICY))["items"]
        key = lambda matches: matches[0]["id"] if matches else None
        self.assertEqual(key(after), 'FT-BAS')
        self.assertNotEqual(key(before), key(after))

    def test_compatible_is_explained(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 280}
        result = self.result(query)
        self.assertEqual(result["items"][1]["fixture_evidence"], ['jets-6'])

    def test_direct_ranks_above_earlier_compatible(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 280}
        result = self.result(query)
        self.assertEqual(result["items"][0]["id"], 'FT-JET')

    def test_certificate_must_cover_completion(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 280}
        result = self.result(query)
        self.assertEqual(result["not_eligible"]["certificate"], 1)

    def test_can_complete_at_exact_boundary(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 225}
        result = self.result(query)
        self.assertEqual(result["items"][0]["completed_at"], 225)

    def test_scope_must_match(self):
        query = {'district': 'park-c', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 280}
        result = self.result(query)
        self.assertEqual(result["items"], [])

    def test_requested_minutes_cannot_be_bool(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': True, 'latest': 280}
        with self.assertRaises(ValueError):
            self.result(query)

    def test_fixture_compatibility_is_directional(self):
        query = {'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-6', 'minutes': 45, 'latest': 280}
        result = self.result(query)
        self.assertEqual(result["items"][0]["match"], 'direct')

    def test_new_district_requires_current_version(self):
        payload = {'team': 'FT-JET', 'revision': 2, 'territory': 'park-a', 'ticket': 'CITY-244'}
        with self.assertRaisesRegex(ValueError, '版次'):
            apply('suspend_district', payload, RECORDS, POLICY, CONTEXT)

    def test_confirmed_work_prevents_overlapping_dispatch(self):
        job = {"district": "park-a", "repair": "gasket", "edition": "jets-7", "minutes": 20, "latest": 280}
        result = apply("dispatch_service", {"team": "FT-JET", "revision": 1, "job_id": "JOB-55", "request": job},
                       RECORDS, POLICY, CONTEXT)
        updated, receipt = result["changes"]
        following = self.result(job, [updated])["items"][0]
        self.assertEqual(receipt["end"], following["begin_minute"])
        self.assertEqual(following["minutes_left"], 60)

import http.client, json
from threading import Thread

from app.access import Actor
from app.http_api import create_server
from tests.support import CatalogCase

VIEW_TOKEN = "scenario-viewer-token-local-only-0001"
PUBLISH_TOKEN = "scenario-publisher-token-local-0002"
EDIT_TOKEN = "scenario-editor-token-local-00003"


class HttpScenarioTests(CatalogCase):
    def setUp(self):
        super().setUp()
        tokens = {VIEW_TOKEN: Actor("v", "viewer"), EDIT_TOKEN: Actor("e", "editor"),
                  PUBLISH_TOKEN: Actor("p", "publisher")}
        self.server = create_server(("127.0.0.1", 0), self.catalog, tokens)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.shutdown)
        self.seed()

    def shutdown(self):
        self.server.shutdown()
        self.server.server_close()

    def call(self, path, token, body, key=None):
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        client = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            client.request("POST", path, json.dumps(body), headers)
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    def test_scenario_over_http(self):
        query = {"district": "park-a", "repair": "gasket", "edition": "jets-7",
                 "minutes": 10, "latest": 244}
        status, result = self.call("/v1/search", VIEW_TOKEN, {"query": query})
        self.assertEqual(status, 200)
        self.assertEqual(result["items"][0]["id"], "DR-A")

        status, body = self.call("/v1/operate", VIEW_TOKEN,
                                 {"command": "revoke_certificate", "expected_generation": 1,
                                  "payload": {"team": "DR-B", "revision": 1, "reason": "x"}}, "rv")
        self.assertEqual(status, 403)

        status, body = self.call("/v1/operate", PUBLISH_TOKEN,
                                 {"command": "revoke_certificate", "expected_generation": 1,
                                  "payload": {"team": "DR-B", "revision": 1, "reason": "年检"}}, "rv")
        self.assertEqual(status, 200)
        self.assertTrue(body["response"]["revoked"])

        status, after = self.call("/v1/search", VIEW_TOKEN, {"query": query})
        self.assertEqual(status, 200)
        self.assertNotIn("DR-B", [item["id"] for item in after["items"]])
        self.assertGreaterEqual(after["not_eligible"].get("certificate_revoked", 0), 1)

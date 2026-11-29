import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import create_app
from model_settings import PROVIDERS
from test_app import call


class ModelSettingsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = create_app(Path(temp.name) / "calendar.sqlite3")
        self.client = self.app.test_client()

    def save(self, provider, model="custom-model", key="fixture-key"):
        return self.client.put("/api/model-settings", json={
            "provider": provider, "model": model, "api_key": key
        })

    def test_key_is_scoped_to_browser_and_provider(self):
        with patch.dict("os.environ", {}, clear=True):
            result = self.save("qwen")
            self.assertEqual(result.status_code, 200)
            self.assertIn("HttpOnly", result.headers["Set-Cookie"])
            self.assertNotIn(b"fixture-key", result.data)
            public = self.client.get("/api/model-settings")
            self.assertTrue(public.json["saved"])
            self.assertNotIn(b"fixture-key", public.data)
            self.assertEqual(self.save("qwen", "new-model", "").status_code, 200)
            self.assertEqual(self.save("openai", key="").status_code, 400)
            self.assertEqual(self.client.get("/api/status").json["model"], "new-model")
            other = self.app.test_client()
            self.assertFalse(other.get("/api/status").json["configured"])
            self.client.delete("/api/model-settings")
            self.assertFalse(self.client.get("/api/status").json["configured"])
            self.assertEqual(self.save("qwen", key="").status_code, 400)

    def test_every_provider_routes_chat_and_tools_to_its_endpoint(self):
        for provider, (_, base, _) in PROVIDERS.items():
            with self.subTest(provider=provider):
                self.assertEqual(self.save(provider).status_code, 200)
                replies = iter([call("search_items", query="读书会"), {"content":"本次没有查到记录。"}])
                bodies = []
                def respond(req, timeout):
                    self.assertEqual(req.full_url, base + "/chat/completions")
                    self.assertEqual(req.get_header("Authorization"), "Bearer fixture-key")
                    bodies.append(json.loads(req.data))
                    return BytesIO(json.dumps({"choices":[{"message":next(replies)}]}).encode())
                with patch("agent.urlopen", side_effect=respond):
                    result = self.client.post(f"/api/sessions/{uuid4()}/messages", json={
                        "request_id":str(uuid4()), "message":"查询读书会"
                    })
                self.assertEqual(result.status_code, 200, result.json)
                self.assertEqual(bodies[0]["model"], "custom-model")
                self.assertEqual(len(bodies[0]["tools"]), 4)
                self.assertEqual(bodies[1]["messages"][-1]["role"], "tool")
                self.assertEqual(result.json["trace"][0]["name"], "search_items")

    def test_model_directory_and_workspace_use_only_selected_key(self):
        self.client.put("/api/model-settings", json=dict(provider="anthropic", model="claude-a", api_key="fixture-a", workspace="wrk_abc"))
        def directory(req, timeout):
            self.assertEqual(req.full_url, "https://api.anthropic.com/v1/models")
            self.assertEqual(req.get_header("X-api-key"), "fixture-a")
            self.assertEqual(req.get_header("Anthropic-workspace-id"), "wrk_abc")
            return BytesIO(b'{"data":[{"id":"claude-c"},{"id":"claude-b"}]}')
        with patch("model_settings.urlopen", side_effect=directory):
            result = self.client.post("/api/model-settings/models", json=dict(provider="anthropic", workspace="wrk_abc"))
            self.assertEqual(result.json, {"models":["claude-b", "claude-c"]})
            self.assertEqual(self.client.post("/api/model-settings/models", json={"provider":"openai"}).status_code, 400)

    def test_invalid_configuration_preserves_active_model(self):
        self.save("openai")
        for provider, model, key in [("bogus", "a", "k"), ("openai", "", "k"), ("qwen", "a", "k\nx")]:
            self.assertEqual(self.save(provider, model, key).status_code, 400)
        self.assertEqual(self.client.get("/api/status").json["model"], "custom-model")

    def test_other_keys_are_not_forwarded_to_web_reader(self):
        self.save("google")
        with patch("agent.urlopen") as network:
            response = self.client.post(f"/api/sessions/{uuid4()}/messages", json={
                "request_id":str(uuid4()), "message":"https://example.edu/notice"
            })
        self.assertEqual(response.status_code, 200)
        self.assertIn("粘贴", response.json["reply"])
        network.assert_not_called()


if __name__ == "__main__":
    unittest.main()


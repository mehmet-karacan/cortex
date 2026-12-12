import httpx
import unittest

from apps.management.models import (
    DEEPSEEK, EMBEDDING, LiteLLM, ModelFault, candidate_explanation, embedding_dimensions, usage_metrics,
)


class ModelTests(unittest.TestCase):
    def test_missing_and_inconsistent_usage_not_zero(self):
        self.assertEqual(usage_metrics({}, DEEPSEEK), (None, None, None, None, "MISSING", None, "UNKNOWN"))
        bad = {"usage": {"prompt_tokens": 1, "completion_tokens": 2, "prompt_tokens_details": {"cached_tokens": 3}}}
        self.assertEqual(usage_metrics(bad, DEEPSEEK)[4:], ("INCONSISTENT", None, "UNKNOWN"))

    def test_cache_and_reasoning_are_subsets(self):
        body = {"usage": {"prompt_tokens": 100, "completion_tokens": 10,
                          "prompt_tokens_details": {"cached_tokens": 5},
                          "completion_tokens_details": {"reasoning_tokens": 3}}}
        self.assertEqual(usage_metrics(body, DEEPSEEK), (100, 10, 5, 3, "MEASURED", 42000, "CALCULATED"))

    def test_blocked_never_calls_network_and_redirect_rejected(self):
        attempted = []
        def handle(request):
            attempted.append(request.url.path)
            return httpx.Response(302, headers={"location": "https://untrusted.invalid"})
        with LiteLLM(base="https://test.invalid/v1", origin="https://test.invalid", key="mock",
                     transport=httpx.MockTransport(handle)) as model:
            with self.assertRaisesRegex(ModelFault, "^MODEL_BLOCKED$"):
                model.call("GLM-5.3-Flash-IT", "completion", {})
            self.assertFalse(attempted)
            with self.assertRaisesRegex(ModelFault, "^MODEL_REQUEST_REJECTED$"):
                model.call(EMBEDDING, "embedding", {"input": ["synthetic"]})
            self.assertEqual(attempted, ["/v1/embeddings"])

    def test_requires_allowed_proof_and_never_verified(self):
        body = {"choices": [{"message": {"content": '{"summary":"Örnek","evidence_ids":["a"]}'}}]}
        with self.assertRaisesRegex(ModelFault, "ENRICHMENT_PROOF_REJECTED"):
            candidate_explanation(body, {"a": {"restricted"}}, {"public"})
        output = candidate_explanation(body, {"a": {"restricted"}}, {"restricted"})
        self.assertEqual(output["status"], "CANDIDATE")
        self.assertEqual(embedding_dimensions({"data": [{"embedding": [1.0, 3]}]}), 2)
        with self.assertRaises(ModelFault):
            embedding_dimensions({"data": [{"embedding": [float("nan")]}]})

import httpx
import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from apps.management.models import (
    DEEPSEEK, EMBEDDING, QWEN, LiteLLM, ModelFault, candidate_explanation, embedding_dimensions, request_limits, usage_metrics,
)
from apps.management.build_models import BuildPolicy


class ModelTests(unittest.TestCase):
    def test_verified_known_model_without_metadata_uses_its_input_contract(self):
        profile = {"operation": "completion", "input_limit": None, "output_limit": None}
        request = {"messages": [{"role": "user", "content": "x" * 10000}], "max_tokens": 4096}
        result = request_limits(QWEN, "completion", request, max_output=4096, profile=profile)
        self.assertEqual(result.input_tokens, 10320)
        for alias, limit in ((QWEN, 8192), ("fixture/custom", None)):
            with self.subTest(alias=alias, limit=limit), self.assertRaisesRegex(ModelFault, "ANALYSIS_CONTEXT_LIMIT"):
                request_limits(alias, "completion", request, max_output=4096, profile=profile | {"input_limit": limit})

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

    def test_embedding_response_must_match_the_pinned_deployment(self):
        pinned = sha256(b"deployment-a").hexdigest()
        for deployment in ("deployment-a", "deployment-b", None):
            with self.subTest(deployment=deployment):
                headers = {"x-litellm-model-id": deployment} if deployment else {}
                reply = httpx.Response(200, headers=headers, json={"data": []})
                with LiteLLM(base="https://test.invalid/v1", origin="https://test.invalid", key="mock",
                             transport=httpx.MockTransport(lambda _request: reply)) as model:
                    model.embedding_deployment_sha256 = pinned
                    if deployment == "deployment-a":
                        self.assertEqual(model.call(EMBEDDING, "embedding", {"input": ["synthetic"]})["data"], [])
                    else:
                        with self.assertRaisesRegex(ModelFault, "^EMBEDDING_DEPLOYMENT_MISMATCH$"):
                            model.call(EMBEDDING, "embedding", {"input": ["synthetic"]})

    def test_build_policy_round_trips_the_embedding_deployment(self):
        pinned = sha256(b"deployment-a").hexdigest()
        settings = {"maximum_nano_usd": "20000000", "maximum_requests": "24", "revision": "fixture",
                    "embedding_deployment_sha256": pinned}
        policy = BuildPolicy.from_settings(settings)
        self.assertEqual(BuildPolicy.from_settings(policy.as_settings()).embedding_deployment_sha256, pinned)
        with self.assertRaisesRegex(ModelFault, "^EMBEDDING_DEPLOYMENT_INVALID$"):
            BuildPolicy.from_settings(settings | {"embedding_deployment_sha256": "Embedding-IT"})

    def test_completion_read_window_preserves_embedding_timeout_and_unknown_outcome(self):
        reads = []

        def handle(request):
            reads.append(request.extensions["timeout"]["read"])
            if request.url.path.endswith("/chat/completions"):
                raise httpx.ReadTimeout("fixture")
            return httpx.Response(200, json={"data": []})

        with LiteLLM(base="https://test.invalid/v1", origin="https://test.invalid", key="mock",
                     transport=httpx.MockTransport(handle)) as model:
            model.call(EMBEDDING, "embedding", {"input": ["synthetic"]})
            with self.assertRaisesRegex(ModelFault, "MODEL_TRANSPORT_UNKNOWN") as failure:
                model.call(DEEPSEEK, "completion", {"max_tokens": 3150})
            self.assertTrue(failure.exception.unknown)
        self.assertEqual(reads, [20, 180])

    def test_role_assignment_uses_enabled_priced_alias_and_separate_verifier(self):
        allowed = "fixture/explicit-model"
        denied = "fixture/disabled-model"
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "models.json"
            definition = dict(enabled=True, input_limit=8192, input_nano_usd=100, output_nano_usd=200, cache_nano_usd=50)
            path.write_text(json.dumps({allowed: definition, denied: definition | {"enabled": False}}), encoding="utf-8")
            settings = {"CORTEX_MODEL_PROFILE_PATH": str(path), "CORTEX_BUILD_MODEL_MAX_NANO_USD": "20000000",
                        "CORTEX_BUILD_MODEL_MAX_ATTEMPTS": "24", "CORTEX_BUILD_MODEL_REVISION": "fixture",
                        "CORTEX_BUILD_SYNTHESIS_MODEL": allowed}
            with patch.dict("os.environ", settings, clear=True):
                self.assertEqual(BuildPolicy.environment().assignments["Sentez"], allowed)
                self.assertEqual(usage_metrics({"usage": {"prompt_tokens": 10, "completion_tokens": 5}}, allowed)[5], 2000)
            with patch.dict("os.environ", settings | {"CORTEX_BUILD_VERIFICATION_MODEL": allowed}, clear=True):
                with self.assertRaisesRegex(ModelFault, "BUILD_MODEL_ROLES_INVALID"):
                    BuildPolicy.environment()
            with patch.dict("os.environ", settings | {"CORTEX_BUILD_SYNTHESIS_MODEL": denied}, clear=True):
                with self.assertRaisesRegex(ModelFault, "MODEL_BLOCKED"):
                    BuildPolicy.environment()

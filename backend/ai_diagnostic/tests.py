"""
Automated tests for the AutoMend API.

Run with:  python manage.py test ai_diagnostic
LLM calls are mocked, so no API key or model server is needed.
"""
import json
import tempfile
from unittest import mock

from django.test import TestCase, override_settings

from ai_diagnostic.models import Conversation, ConversationMetadata
from pc_diagnostic import views
from pc_diagnostic.llm.base import LLMProvider
from pc_diagnostic.llm.factory import FallbackLLMProvider

FAKE_TELEMETRY = {
    'timestamp': '2026-01-01T00:00:00',
    'system_info': {'platform': 'Windows'},
    'cpu': {'total_usage': 95.0, 'temperature': None},
    'memory': {'percentage': 40.0, 'total': 16 * 1024 ** 3},
    'issue_specific': {},
}


class _FailingProvider(LLMProvider):
    def complete(self, prompt, temperature=0.7, max_tokens=4000):
        raise RuntimeError('boom')

    def get_provider_name(self):
        return 'Failing'


class _EchoProvider(LLMProvider):
    def __init__(self, content='ok'):
        self.content = content

    def complete(self, prompt, temperature=0.7, max_tokens=4000):
        return {'content': self.content, 'model': 'echo', 'finish_reason': 'stop',
                'usage': {'total_tokens': 3}, 'metadata': {}}

    def get_provider_name(self):
        return 'Echo'


class LLMFallbackTests(TestCase):
    def test_falls_back_to_next_provider_at_request_time(self):
        chain = FallbackLLMProvider([_FailingProvider(), _EchoProvider('hello')])
        self.assertEqual(chain.complete('x')['content'], 'hello')
        self.assertEqual(chain.get_provider_name(), 'Echo')

    def test_raises_when_every_provider_fails(self):
        with self.assertRaises(RuntimeError):
            FallbackLLMProvider([_FailingProvider()]).complete('x')


class HelperTests(TestCase):
    def test_parse_mcp_tasks_handles_code_fence(self):
        text = 'blah <MCP_TASKS>```json\n{"issue_type": "hardware"}\n```</MCP_TASKS>'
        self.assertEqual(views.parse_mcp_tasks(text)['issue_type'], 'hardware')

    def test_parse_mcp_tasks_invalid_json(self):
        self.assertEqual(views.parse_mcp_tasks('<MCP_TASKS>{oops</MCP_TASKS>'), {})

    def test_offline_analysis_without_cpu_or_memory_data(self):
        # Used to raise NameError for "slow" issues when telemetry was empty
        text = views.generate_mock_analysis('my pc is slow', {})
        self.assertIn('Recommended Solutions', text)

    def test_hardware_heuristic_tolerates_missing_temperature(self):
        self.assertFalse(views.looks_like_hardware_issue('slow pc', FAKE_TELEMETRY))
        self.assertTrue(views.looks_like_hardware_issue('screen has lines', FAKE_TELEMETRY))


class PredictEndpointTests(TestCase):
    def test_requires_input(self):
        res = self.client.post('/api/predict/', {}, content_type='application/json')
        self.assertEqual(res.status_code, 400)

    @mock.patch('pc_diagnostic.views.get_llm_provider', side_effect=RuntimeError('offline'))
    def test_offline_fallback(self, _):
        res = self.client.post('/api/predict/', {'input_text': 'screen flickering',
                                                 'telemetry_data': FAKE_TELEMETRY},
                               content_type='application/json')
        data = res.json()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(data['ai_provider'], 'Offline Mock Engine')
        self.assertTrue(data['is_hardware_issue'])
        self.assertIn('hardware_issue_details', data)

    @mock.patch('pc_diagnostic.views.get_llm_provider')
    def test_llm_hardware_classification(self, get_provider):
        get_provider.return_value = _EchoProvider(
            'Diagnosis <MCP_TASKS>{"issue_type": "hardware", "hardware_component": "GPU"}</MCP_TASKS>'
        )
        res = self.client.post('/api/predict/', {'input_text': 'lines on screen',
                                                 'telemetry_data': FAKE_TELEMETRY},
                               content_type='application/json')
        data = res.json()
        self.assertEqual(data['ai_provider'], 'Echo')
        self.assertEqual(data['hardware_issue_details']['component'], 'GPU')


class HealthAndFileTests(TestCase):
    def test_health(self):
        data = self.client.get('/api/health/').json()
        self.assertEqual(data['status'], 'ok')
        self.assertIn('llm', data)

    def test_report_download_missing_is_404(self):
        self.assertEqual(self.client.get('/api/download_report/nope.json/').status_code, 404)

    def test_report_download_blocks_traversal(self):
        res = self.client.get('/api/download_report/..%2Fmanage.py/')
        self.assertEqual(res.status_code, 404)


class ConversationApiTests(TestCase):
    def test_unknown_conversation_is_404(self):
        res = self.client.get('/api/conversations/00000000-0000-0000-0000-000000000000/')
        self.assertEqual(res.status_code, 404)

    def test_bulk_save_without_timestamps(self):
        payload = {'messages': [{'type': 'user', 'content': 'PC is slow'},
                                {'type': 'assistant', 'content': 'Try X', 'usage': {'total_tokens': 5}}]}
        res = self.client.post('/api/conversations/save-bulk/', json.dumps(payload),
                               content_type='application/json')
        self.assertEqual(res.status_code, 201, res.content)
        conv = Conversation.objects.get()
        self.assertEqual(conv.title, 'PC is slow')
        self.assertEqual(conv.metadata.total_tokens, 5)

    def test_add_message_creates_missing_metadata(self):
        conv = Conversation.objects.create(title='New Conversation')
        self.assertFalse(ConversationMetadata.objects.filter(conversation=conv).exists())
        res = self.client.post(f'/api/conversations/{conv.id}/messages/',
                               {'message_type': 'user', 'content': 'hi'},
                               content_type='application/json')
        self.assertEqual(res.status_code, 201, res.content)

    def test_add_message_rejects_bad_type(self):
        conv = Conversation.objects.create(title='t')
        res = self.client.post(f'/api/conversations/{conv.id}/messages/',
                               {'message_type': 'robot', 'content': 'hi'},
                               content_type='application/json')
        self.assertEqual(res.status_code, 400)


class CompatibilityEndpointTests(TestCase):
    @mock.patch('pc_diagnostic.views.get_llm_provider')
    def test_ai_unavailable_returns_503(self, get_provider):
        get_provider.return_value = _FailingProvider()
        get_provider.return_value.complete = mock.Mock(side_effect=RuntimeError('all down'))
        res = self.client.post('/api/compatibility/recommendations/',
                               {'current_system': {'cpu': {'name': 'x'}}, 'budget': 20000},
                               content_type='application/json')
        self.assertEqual(res.status_code, 503)

    def test_bad_budget_is_400(self):
        res = self.client.post('/api/compatibility/recommendations/',
                               {'current_system': {'cpu': {'name': 'x'}}, 'budget': 'lots'},
                               content_type='application/json')
        self.assertEqual(res.status_code, 400)

    @mock.patch('pc_diagnostic.views.get_llm_provider')
    def test_compatibility_status_parsing(self, get_provider):
        get_provider.return_value = _EchoProvider('1. **Compatibility Status**: NO - this is INCOMPATIBLE')
        res = self.client.post('/api/compatibility/check/',
                               {'current_system': {'cpu': {'name': 'x'}}, 'proposed_upgrade': {'gpu': 'y'}},
                               content_type='application/json')
        data = res.json()
        self.assertEqual(data['compatibility_status'], 'NO')
        self.assertFalse(data['compatible'])

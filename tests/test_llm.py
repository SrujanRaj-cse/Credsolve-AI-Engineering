import os, unittest
from unittest.mock import patch
import urllib.error
from llm import assess

class LLMFallbackTests(unittest.TestCase):
    def test_missing_key_uses_local_policy_without_network(self):
        with patch.dict(os.environ, {}, clear=True):
            result,meta=assess('The collection dashboard is showing incorrect numbers.')
        self.assertEqual(result['kind'],'bug'); self.assertEqual(meta['provider'],'local')
    def test_provider_timeout_falls_back_with_visible_reason(self):
        with patch.dict(os.environ, {'GROQ_API_KEY':'test-key'}), patch('llm.urllib.request.urlopen',side_effect=TimeoutError('timed out')):
            result,meta=assess('We need AI to improve agent productivity.')
        self.assertEqual(result['kind'],'feature'); self.assertEqual(meta['provider'],'local_fallback'); self.assertIn('timed out',meta['reason'])
    def test_malformed_structured_response_uses_fallback(self):
        class Response:
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def read(self,n):return b'{"choices":[{"message":{"content":"not json"}}]}'
        with patch.dict(os.environ, {'GROQ_API_KEY':'test-key'}), patch('llm.urllib.request.urlopen',return_value=Response()):
            result,meta=assess('We need AI to improve agent productivity.')
        self.assertEqual(result['kind'],'feature'); self.assertEqual(meta['provider'],'local_fallback')

if __name__=='__main__':unittest.main()

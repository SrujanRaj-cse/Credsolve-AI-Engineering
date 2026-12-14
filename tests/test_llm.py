import os, unittest, json
from unittest.mock import patch
import urllib.error
from llm import assess
from agent import GroqProvider

class LLMFallbackTests(unittest.TestCase):
    def test_groq_provider_complete_supports_text_and_tool_calls_with_fake_http_transport(self):
        replies=[
            {'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':'{"kind":"bug"}'}}],'usage':{'prompt_tokens':3,'completion_tokens':2}},
            {'choices':[{'finish_reason':'tool_calls','message':{'role':'assistant','content':None,'tool_calls':[{'id':'x','function':{'name':'search_logs','arguments':'{"query":"errors"}'}}]}}]},
        ]
        class FakeHTTPServer:
            requests=[]
            def urlopen(self,request,timeout):
                self.requests.append((request,timeout));payload=json.dumps(replies.pop(0)).encode()
                class Response:
                    def __enter__(self):return self
                    def __exit__(self,*args):pass
                    def read(self,limit):return payload
                return Response()
        server=FakeHTTPServer()
        with patch.dict('os.environ',{'LLM_API_KEY':'test-key'}):
            provider=GroqProvider();provider.base='http://fake-groq.test/v1'
            with patch('agent.urllib.request.urlopen',side_effect=server.urlopen):
                text=provider.complete([{'role':'user','content':'test'}],None)
                tool=provider.complete([{'role':'user','content':'test'}],[{'type':'function'}])
        self.assertEqual(text['final']['kind'],'bug');self.assertNotIn('tool_calls',text)
        self.assertEqual(tool['tool_calls'][0]['name'],'search_logs');self.assertEqual(tool['tool_calls'][0]['arguments'],{'query':'errors'})

    def test_groq_provider_rejects_truncated_replies_and_requests_patch_sized_tokens(self):
        reply={'choices':[{'finish_reason':'length','message':{'role':'assistant','content':'{"partial":'}}]}
        class FakeHTTPServer:
            body=None
            def urlopen(self,request,timeout):
                self.body=json.loads(request.data)
                class Response:
                    def __enter__(self):return self
                    def __exit__(self,*args):pass
                    def read(self,limit):return json.dumps(reply).encode()
                return Response()
        server=FakeHTTPServer()
        with patch.dict(os.environ,{'LLM_API_KEY':'test-key'}):
            provider=GroqProvider();provider.base='http://fake-groq.test/v1'
            with patch('agent.urllib.request.urlopen',side_effect=server.urlopen):
                with self.assertRaisesRegex(ValueError,'truncated'):
                    provider.complete([{'role':'user','content':'patch application.py'}],[])
        self.assertGreaterEqual(server.body['max_completion_tokens'],8000)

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

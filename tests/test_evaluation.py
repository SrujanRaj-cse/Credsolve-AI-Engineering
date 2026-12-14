import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import evaluation

class LiveEvaluationTests(unittest.TestCase):
    def test_live_evaluation_runs_agent_and_real_repair_loop_path(self):
        with tempfile.TemporaryDirectory() as temp:
            cases=[{'id':'case-1','text':'A reproducible bug report is broken.','expected_kind':'bug','sufficient':False}]
            data=Path(temp)/'cases.json';data.write_text(json.dumps(cases))
            agent_result={'provider':'groq','classification':{'kind':'bug','confidence':.9,'rationale':'Actual model result','sufficient_context':False},'question':'Which users are affected?','model_calls':[{'input_tokens':10,'output_tokens':8}],'tool_trace':[]}
            repair_result={'ok':False,'status':'escalated','patch_attempts':3,'model_calls':[{'input_tokens':20,'output_tokens':10}]}
            with patch.object(evaluation,'DATA',data),patch.dict(os.environ,{'GROQ_API_KEY':'test-key'}),patch('app.SCENARIOS',{'fake-scenario':('Fake scenario','A reproducible test bug report.')}),patch('agent.run_agent',return_value=agent_result) as run_agent,patch('agent.run_sandbox_resolution',return_value=repair_result) as repair,patch('sandbox.reproduce',return_value={'observations':[],'baseline_tests':{'ok':False}}):
                result=evaluation.evaluate_live()
            self.assertEqual(result['succeeded'],1);self.assertEqual(result['cases'][0]['actual'],'bug')
            self.assertEqual(run_agent.call_count,2);repair.assert_called_once()
            self.assertEqual(result['repair_loop']['cases'][0]['status'],'escalated')

if __name__=='__main__':unittest.main()

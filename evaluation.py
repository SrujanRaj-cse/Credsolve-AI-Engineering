"""Small, repeatable quality set for policy decisions; reports results, not just a score."""
from engine import classify_request, next_question, resolution_after_tests, merge_stakeholder_position

def run_evaluation():
    checks=[]
    def check(name,fn):
        try: ok=bool(fn()); detail='passed' if ok else 'assertion failed'
        except Exception as e: ok=False; detail=str(e)
        checks.append({'name':name,'passed':ok,'detail':detail})
    check('ambiguous dashboard stays a bug investigation',lambda: classify_request('The collection dashboard is showing incorrect numbers.')['kind']=='bug')
    check('ambiguous dashboard asks for date/value evidence',lambda: 'date' in next_question('The collection dashboard is showing incorrect numbers.',[])['text'].lower())
    check('productivity is a product requirement',lambda: classify_request('We need AI to improve agent productivity.')['kind']=='feature')
    check('productivity context is incomplete',lambda: not classify_request('We need AI to improve agent productivity.')['sufficient_context'])
    check('after-hours restriction is investigated as policy/config',lambda: classify_request('The system is not allowing agents to call customers after 7 PM. Please fix this.')['kind']=='configuration')
    check('new policy evidence can revise the classification',lambda: classify_request('After 7 PM calls are blocked, but approved policy allows this segment until 9 PM.')['kind']=='bug')
    check('similar historical reports can be flagged for duplicate review',lambda: classify_request('Collection dashboard is showing incorrect numbers',['Collection dashboard is showing incorrect numbers'])['kind']=='duplicate')
    check('ambiguous free text routes to enhancement',lambda: classify_request('Can we make this a little easier?')['kind']=='enhancement')
    check('failed test escalates without resolving',lambda: resolution_after_tests(False,'expected 104; got 99')['status']=='escalated' and not resolution_after_tests(False,'expected 104; got 99')['resolved'])
    check('passed tests still require human review',lambda: resolution_after_tests(True,'ok')['status']=='awaiting_approval')
    def conflict():
        s=merge_stakeholder_position([], 'Ops','CSV export required'); s=merge_stakeholder_position(s,'Compliance','CSV export disabled'); return s['conflict'] and len(s['positions'])==2 and not s['approved']
    check('conflicting stakeholder views remain preserved',conflict)
    check('question avoids asking for known date evidence',lambda: 'date range' not in next_question('Collection dashboard', ['The date range is last week'])['text'].lower())
    passed=sum(x['passed'] for x in checks)
    return {'suite':'ResolveDesk policy evaluation v1','passed':passed,'total':len(checks),'score':round(passed/len(checks),2),'checks':checks,'note':'Deterministic checks do not measure Groq quality; run with GROQ_API_KEY and review sampled cases separately.'}

if __name__ == '__main__':
    import json
    print(json.dumps(run_evaluation(), indent=2))

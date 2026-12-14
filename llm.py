"""Small, bounded Groq adapter. Local policy remains available when the provider is absent."""
import json, os, time, urllib.request, urllib.error
from env_config import load_local_env
load_local_env()
from engine import classify_request, next_question

MODEL = os.environ.get('GROQ_MODEL', 'openai/gpt-oss-120b')
BASE = 'https://api.groq.com/openai/v1/chat/completions'

def assess(text, history=None):
    key = os.environ.get('GROQ_API_KEY')
    local = classify_request(text, history)
    if not key:
        return local, {'provider':'local', 'reason':'GROQ_API_KEY is not configured', 'latency_ms':0}
    prompt = ('Classify this internal operations request. Return ONLY JSON with keys kind (bug|feature|enhancement|configuration|duplicate), confidence (0..1), rationale (one sentence), sufficient_context (boolean), question (one relevant follow-up). Do not invent policy. A time restriction could be compliance or configuration; investigate before asserting a bug. Request: ' + text[:2000] + '\nKnown context: ' + ' | '.join((history or [])[-8:])[:2000])
    started = time.monotonic()
    try:
        data = json.dumps({'model': MODEL, 'messages':[{'role':'system','content':'You are an evidence-first product and engineering triage agent. Be concise. Output valid JSON only.'},{'role':'user','content':prompt}], 'temperature':0.1, 'max_tokens':350, 'response_format':{'type':'json_object'}}).encode()
        req = urllib.request.Request(BASE, data=data, headers={'Authorization':'Bearer '+key, 'Content-Type':'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=12) as resp: payload = json.loads(resp.read(50000))
        content = payload['choices'][0]['message']['content']
        out = json.loads(content)
        allowed = {'bug','feature','enhancement','configuration','duplicate'}
        if out.get('kind') not in allowed or not isinstance(out.get('rationale'), str) or not isinstance(out.get('sufficient_context'), bool): raise ValueError('Schema mismatch')
        out['confidence'] = max(0,min(1,float(out.get('confidence',.5))))
        out['needs_human_review'] = out['confidence'] < .65
        out['signals'] = local['signals']
        out['question'] = str(out.get('question',''))[:400]
        return out, {'provider':'groq','model':MODEL,'latency_ms':int((time.monotonic()-started)*1000)}
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError, json.JSONDecodeError, OSError) as e:
        return local, {'provider':'local_fallback','reason':str(e)[:160], 'latency_ms':int((time.monotonic()-started)*1000)}

def ask(text, history=None):
    out, meta = assess(text, history)
    q = out.pop('question', '') or next_question(text, history or [])['text']
    return out, q, meta

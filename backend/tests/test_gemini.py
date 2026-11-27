"""Gemini SDK serialization checks using fake HTTP, never a model service."""
import json
import httpx
import pytest
from google import genai
from google.genai import types
from app.config import Settings
from app.providers import Provider


def test_gemini_requires_free_tier_confirmation():
    with pytest.raises(ValueError,match='Free-tier'):
        Provider(Settings(provider='gemini',gemini_api_key='fake-test-key'))


def test_gemini_rejects_unreviewed_models():
    with pytest.raises(ValueError,match='model pair'):
        Provider(Settings(provider='gemini',gemini_api_key='fake',gemini_free_tier_confirmed=True,gemini_chat_model='unreviewed'))


def test_gemini_sdk_contract():
    requests=[]
    def handler(request):
        body=json.loads(request.content);requests.append((request.url.path,body))
        if 'embedContent' in request.url.path:
            return httpx.Response(200,json={'embedding':{'values':[0.1,0.2,0.3]}})
        if 'batchEmbedContents' in request.url.path:
            return httpx.Response(200,json={'embeddings':[{'values':[0.1,0.2,0.3]} for _ in body['requests']]})
        return httpx.Response(200,json={'candidates':[{'content':{'role':'model','parts':[{'text':'Leave is 24 days. [S1]'}]},'finishReason':'STOP'}]})
    p=Provider(Settings(provider='gemini',gemini_api_key='fake-test-key',gemini_free_tier_confirmed=True))
    p.gclient=genai.Client(api_key='fake-test-key',http_options=types.HttpOptions(
        httpx_client=httpx.Client(transport=httpx.MockTransport(handler)),retry_options=types.HttpRetryOptions(attempts=1)))
    assert p.embed(['handbook'])[0]==[0.1,0.2,0.3]
    assert p.embed(['question'],purpose='query')[0]==[0.1,0.2,0.3]
    history=[{'role':'user','content':'Leave?'},{'role':'assistant','content':'Policy [S1]'}]
    assert p.rewrite('How many days?',history)
    assert '[S1]' in p.answer('How many days?',history,[{'id':'S1','filename':'x.pdf','page':1,'excerpt':'24 days'}])
    assert requests[0][1]['requests'][0]['taskType']=='RETRIEVAL_DOCUMENT'
    assert requests[1][1]['requests'][0]['taskType']=='RETRIEVAL_QUERY'
    assert requests[-1][1]['generationConfig']['thinkingConfig']['thinking_level']=='MINIMAL'
    assert requests[-1][1]['contents'][1]['role']=='model'
    assert 'systemInstruction' in requests[-1][1]
    assert not requests[-1][1].get('tools')

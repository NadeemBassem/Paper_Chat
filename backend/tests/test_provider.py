"""SDK request/response contract checks with a fake HTTP transport, no network."""
import json
import httpx
from openai import OpenAI
from app.config import Settings
from app.providers import Provider


def test_real_adapter_request_shapes_without_network():
    requests=[]
    def handler(request):
        body=json.loads(request.content);requests.append((request.url.path,body))
        if request.url.path.endswith('/embeddings'):
            return httpx.Response(200,json={'object':'list','model':'test-embedding','data':[
                {'object':'embedding','index':0,'embedding':[0.1,0.2,0.3]}],
                'usage':{'prompt_tokens':3,'total_tokens':3}})
        return httpx.Response(200,json={'id':'resp_test','object':'response','created_at':0,
            'status':'completed','model':'test-model','output':[{'id':'msg_test','type':'message',
            'status':'completed','role':'assistant','content':[{'type':'output_text',
            'text':'Annual leave is 24 days. [S1]','annotations':[]}]}]})
    provider=Provider(Settings(provider='openai',openai_api_key='fake-test-key',chat_model='test-model'))
    provider.client=OpenAI(api_key='fake-test-key',base_url='https://example.test/v1',
        http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert provider.embed(['leave'])==[[0.1,0.2,0.3]]
    history=[{'role':'user','content':'What is the annual leave policy?'}]
    assert provider.rewrite('How many days?',history)
    text=provider.answer('How many days?',history,[{'id':'S1','filename':'handbook.pdf','page':1,'excerpt':'24 days'}])
    assert text=='Annual leave is 24 days. [S1]'
    assert requests[0][1]['model']=='text-embedding-3-small'
    assert requests[1][1]['store'] is False
    assert requests[2][1]['input'][-1]['role']=='user'
    assert 'handbook.pdf' in requests[2][1]['input'][-1]['content']
    assert requests[2][1]['max_output_tokens']==1400


def test_fixture_embedding_is_stable():
    a=Provider(Settings(provider='fixture'))
    assert a.embed(['same text'])==a.embed(['same text'])
    assert len(a.embed(['text'])[0])==256

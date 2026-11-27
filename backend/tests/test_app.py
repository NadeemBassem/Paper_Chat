import io
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from app.config import Settings
from app.main import create_app
from app.rag import split_text


def pdf_bytes(text='The office opens at nine. Annual leave allowance is 24 days.'):
    stream=io.BytesIO()
    pdf=canvas.Canvas(stream)
    pdf.drawString(50,750,text)
    pdf.showPage()
    pdf.drawString(50,750,'Support email is help@example.test. Refunds take seven days.')
    pdf.save()
    return stream.getvalue()

@pytest.fixture
def client(tmp_path):
    app=create_app(Settings(provider='fixture',data_dir=tmp_path,max_distance=0.95))
    with TestClient(app) as client:
        yield client


def session(client):
    return client.post('/api/sessions').json()['session_id']


def upload(client,sid,data=None,name='handbook.pdf'):
    return client.post(f'/api/sessions/{sid}/documents',files={'file':(name,data or pdf_bytes(),'application/pdf')})


def chat(client,sid,message='What is the annual leave allowance?',**kwargs):
    return client.post(f'/api/sessions/{sid}/chat',json={'message':message,**kwargs})


def test_health_and_general(client):
    assert client.get('/api/health').json()['real_llm'] is False
    sid=session(client)
    result=chat(client,sid,mode='general')
    assert result.status_code==200
    assert result.json()['sources']==[]
    assert 'FIXTURE' in result.json()['answer']


def test_document_flow_and_citations(client):
    sid=session(client)
    result=upload(client,sid)
    assert result.status_code==201
    assert result.json()['pages']==2
    response=chat(client,sid)
    assert response.status_code==200
    sources=response.json()['sources']
    assert sources and sources[0]['filename']=='handbook.pdf'
    assert sources[0]['page']==1
    assert '[S1]' in response.json()['answer']
    assert '24 days' in sources[0]['excerpt']
    saved=client.get(f'/api/sessions/{sid}').json()['messages'][-1]
    assert saved['sources']==sources
    assert saved['mode']=='documents'
    follow=chat(client,sid,'And when does the office open?')
    assert follow.status_code==200
    assert len(client.get(f'/api/sessions/{sid}').json()['messages'])==4


def test_no_pdf_and_unknown_session(client):
    assert chat(client,session(client)).status_code==409
    assert chat(client,'missing').status_code==404


def test_file_errors(client):
    sid=session(client)
    assert upload(client,sid,name='wrong.txt').status_code==415
    assert upload(client,sid,b'not a PDF').status_code==415
    assert upload(client,sid,b'%PDF-broken').status_code==422
    assert upload(client,sid,b'%PDF-'+b'x'*(10*1024*1024)).status_code==413


def test_empty_and_encrypted_pdf(client):
    from pypdf import PdfWriter
    writer=PdfWriter();writer.add_blank_page(width=300,height=300)
    data=io.BytesIO();writer.write(data)
    assert upload(client,session(client),data.getvalue()).status_code==422
    writer.encrypt('test-password');data=io.BytesIO();writer.write(data)
    assert upload(client,session(client),data.getvalue()).status_code==422


def test_duplicate_and_filename_safety(client):
    sid=session(client)
    raw=pdf_bytes()
    one=upload(client,sid,raw,name='../../handbook.pdf').json()
    two=upload(client,sid,raw).json()
    assert one['filename']=='handbook.pdf'
    assert two['duplicate'] is True
    assert one['id']==two['id']
    assert len(client.get(f'/api/sessions/{sid}').json()['documents'])==1


def test_session_isolation_and_selection(client):
    a,b=session(client),session(client)
    doc=upload(client,a).json()
    upload(client,b,pdf_bytes('A completely different document.'))
    assert chat(client,b,document_ids=[doc['id']]).status_code==404
    assert chat(client,a,document_ids=['fake']).status_code==404


def test_no_evidence_abstains(client):
    sid=session(client);upload(client,sid)
    client.app.state.rag.settings.max_distance=-1
    data=chat(client,sid,'What is the capital of Mars?').json()
    assert 'could not find enough' in data['answer']
    assert data['sources']==[]


def test_invalid_citations_fail_closed(client,monkeypatch):
    sid=session(client);upload(client,sid)
    monkeypatch.setattr(client.app.state.rag.provider,'answer',lambda *args:'Made up claim [S999]')
    assert 'could not find enough' in chat(client,sid).json()['answer']


def test_blank_input_and_validation(client):
    sid=session(client)
    assert chat(client,sid,'   ',mode='general').status_code==422
    assert chat(client,sid,'a'*4001,mode='general').status_code==422
    assert chat(client,sid,mode='invalid').status_code==422


def test_provider_error_is_safe(client,monkeypatch):
    sid=session(client)
    def fail(*args):raise RuntimeError('SECRET_VALUE_MUST_NOT_LEAK')
    monkeypatch.setattr(client.app.state.rag.provider,'answer',fail)
    result=chat(client,sid,mode='general')
    assert result.status_code==502
    assert 'SECRET' not in result.text


def test_delete(client):
    sid=session(client);upload(client,sid);chat(client,sid)
    assert client.delete(f'/api/sessions/{sid}').status_code==204
    assert client.get(f'/api/sessions/{sid}').status_code==404
    assert client.app.state.rag.collection.get(where={'session_id':sid})['ids']==[]


def test_splitter():
    chunks=split_text('a'*2500)
    assert len(chunks)==3 and max(map(len,chunks))<=1200
    assert split_text('   ')==[]
    with pytest.raises(ValueError):split_text('x',size=10,overlap=10)


def test_missing_provider_config(tmp_path):
    with pytest.raises(ValueError,match='OPENAI_API_KEY'):
        create_app(Settings(provider='openai',openai_api_key='',chat_model='',data_dir=tmp_path))


def test_visual_order_arabic_numbers_are_withheld():
    from app.rag import unreliable_numbers
    assert unreliable_numbers("\ufe8d\ufefb 12")          # shaped Arabic glyph plus multi-digit number
    assert not unreliable_numbers("Leave is 24 days.")     # English path unaffected
    assert not unreliable_numbers("\ufe8d\ufefb no digits")

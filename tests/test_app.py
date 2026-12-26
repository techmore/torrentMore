import io
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ('app.py', 'index.html', 'audiobook-full.html'):
        shutil.copy(ROOT / name, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    sys.modules.pop('app', None)
    import app
    yield app.app.test_client()
    sys.modules.pop('app', None)


def upload(client, filename, **extra):
    metadata = {'title': 'Book', 'tracks': [{'track_index': 0, 'filename': filename}]}
    return client.post('/api/audiobooks/upload', data={
        'metadata': json.dumps(metadata), '0': (io.BytesIO(b'audio'), 'a.mp3'), **extra})


def test_upload_without_cover_round_trips(client):
    book_id = upload(client, 'Chapter 1.mp3').get_json()['id']
    track = client.get(f'/api/audiobooks/{book_id}').get_json()['tracks'][0]
    assert track['filename'] == 'Chapter 1.mp3'
    assert client.get(f'/uploads/{book_id}/Chapter 1.mp3').data == b'audio'


def test_upload_with_cover(client):
    r = upload(client, 'a.mp3', cover=(io.BytesIO(b'img'), 'c.png'))
    assert client.get(f"/uploads/{r.get_json()['id']}/cover.png").data == b'img'


@pytest.mark.parametrize('name', ['../../escaped.mp3', '/tmp/escaped.mp3', '..\\..\\escaped.mp3'])
def test_upload_stays_in_its_folder(client, tmp_path, name):
    book_id = upload(client, name).get_json()['id']
    assert [p.parent for p in tmp_path.rglob('escaped.mp3')] == [tmp_path / 'uploads' / book_id]


@pytest.mark.parametrize('name', ['', '..', 'a/..', None])
def test_bad_track_names_are_refused(client, name):
    assert upload(client, name).status_code == 400


def test_only_web_files_are_public(client):
    assert client.get('/').status_code == 200
    assert client.get('/audiobook-full.html').status_code == 200
    for path in ('/app.py', '/audiobooks.sqlite', '/.git/config', '/static/app.py'):
        assert client.get(path).status_code == 404


def test_other_sites_cannot_call_the_api(client):
    def allowed(origin):
        r = client.get('/api/audiobooks', headers={'Origin': origin})
        return r.headers.get('Access-Control-Allow-Origin')
    assert allowed('http://localhost:8080') == 'http://localhost:8080'
    assert allowed('https://evil.example') is None
    assert allowed('http://localhost.evil.example') is None

import pytest


def test_preview_gemini_requires_independent_developer_secret(monkeypatch):
    from test_app import client
    monkeypatch.setenv('VERCEL_ENV', 'preview')
    monkeypatch.setenv('HISN_ADULT_GEMINI_PREVIEW', '1')
    monkeypatch.setenv('HISN_ADULT_DEVELOPER_TOKEN', 'x' * 40)
    monkeypatch.setenv('GEMINI_API_KEY', 'fictional')
    assert client.post('/api/v1/dev/adult-gemini-smoke', json={'language':'en'}).status_code == 404
    monkeypatch.setenv('VERCEL_ENV', 'production')
    assert client.post('/api/v1/dev/adult-gemini-smoke', headers={'X-Adult-Developer-Token':'x' * 40}, json={'language':'en'}).status_code == 404


def test_preview_smoke_uses_fixed_developer_prompt(monkeypatch):
    from test_app import client
    from adult_testing.gemini_text import AdultGeminiText
    monkeypatch.setenv('VERCEL_ENV', 'preview')
    monkeypatch.setenv('HISN_ADULT_GEMINI_PREVIEW', '1')
    monkeypatch.setenv('HISN_ADULT_DEVELOPER_TOKEN', 'x' * 40)
    monkeypatch.setenv('GEMINI_API_KEY', 'fictional')
    async def stream(self, turns):
        assert len(turns) == 1 and turns[0][0] == 'user'
        yield 'Fictional adult developer response'
    monkeypatch.setattr(AdultGeminiText, 'stream', stream)
    result = client.post('/api/v1/dev/adult-gemini-smoke', headers={'X-Adult-Developer-Token':'x' * 40}, json={'language':'ar'})
    assert result.status_code == 200
    assert result.json()['response'] == 'Fictional adult developer response'
    assert client.post('/api/v1/dev/adult-gemini-smoke', headers={'X-Adult-Developer-Token':'x' * 40}, json={'language':'en', 'prompt':'child data'}).status_code == 422

import asyncio
import json
import httpx
import pytest


def test_adult_provider_is_disabled_on_vercel_and_requires_explicit_opt_in(monkeypatch):
    from adult_testing.gemini_text import adult_provider
    monkeypatch.delenv('HISN_ADULT_AI_TEST', raising=False)
    monkeypatch.setenv('GEMINI_API_KEY', 'fictional-test-key')
    with pytest.raises(RuntimeError): adult_provider(client=None)
    monkeypatch.setenv('HISN_ADULT_AI_TEST', '1')
    monkeypatch.setenv('VERCEL', '1')
    with pytest.raises(RuntimeError): adult_provider(client=None)
    monkeypatch.delenv('VERCEL')
    monkeypatch.setenv('FIRASAH_ENV', 'production')
    with pytest.raises(RuntimeError): adult_provider(client=None)


def test_streams_context_using_server_header_and_sanitizes_provider_errors(monkeypatch):
    from adult_testing.gemini_text import adult_provider, ProviderError
    monkeypatch.delenv('VERCEL', raising=False)
    monkeypatch.setenv('HISN_ADULT_AI_TEST', '1')
    monkeypatch.setenv('GEMINI_API_KEY', 'fictional-test-key')
    def handler(request):
        assert request.headers['x-goog-api-key'] == 'fictional-test-key'
        assert request.url.host == 'generativelanguage.googleapis.com'
        payload = json.loads(request.content)
        assert [item['role'] for item in payload['contents']] == ['user', 'model', 'user']
        return httpx.Response(200, text='data: {"candidates":[{"content":{"parts":[{"text":"مرحبا"}]}}]}\n\n')
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = adult_provider(client=client)
            chunks = [chunk async for chunk in provider.stream([('user', 'Hi'), ('model', 'Hello'), ('user', 'أهلاً')])]
            assert chunks == ['مرحبا']
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(401, text='private provider response'))) as client:
            with pytest.raises(ProviderError, match='AI service unavailable'):
                _ = [chunk async for chunk in adult_provider(client=client).stream([('user', 'test')])]
    asyncio.run(run())


def test_adult_console_preserves_context_and_hides_provider_failures():
    from adult_testing.console import conversation
    from adult_testing.gemini_text import ProviderError
    turns_seen, output = [], []
    class Provider:
        async def stream(self, turns):
            turns_seen.append(list(turns))
            if len(turns_seen) == 2:
                raise ProviderError('sensitive provider detail')
            yield 'reply'
    inputs = iter(['hello', 'second', 'third', '/quit'])
    asyncio.run(conversation(Provider(), lambda _: next(inputs), output.append, language='en'))
    assert turns_seen[0] == [('user', 'hello')]
    assert turns_seen[1] == [('user', 'hello'), ('model', 'reply'), ('user', 'second')]
    assert turns_seen[2] == [('user', 'hello'), ('model', 'reply'), ('user', 'third')]
    assert 'sensitive provider detail' not in ''.join(output)
    assert 'unavailable' in ''.join(output).lower()


def test_stream_handles_safety_blocks_and_explicit_cancellation():
    from adult_testing.gemini_text import AdultGeminiText, ProviderError
    async def run():
        blocked = httpx.MockTransport(lambda _: httpx.Response(200, text='data: {"promptFeedback":{"blockReason":"SAFETY"}}\n\n'))
        async with httpx.AsyncClient(transport=blocked) as client:
            with pytest.raises(ProviderError, match='blocked'):
                _ = [part async for part in AdultGeminiText('test', client).stream([('user', 'hello')])]
        class Delayed(httpx.AsyncByteStream):
            closed = False
            async def __aiter__(self):
                yield b'data: {"candidates":[{"content":{"parts":[{"text":"hello"}]}}]}\n\n'
                await asyncio.sleep(60)
            async def aclose(self): self.closed = True
        stream = Delayed()
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=stream))) as client:
            generator = AdultGeminiText('test', client).stream([('user', 'hello')])
            assert await anext(generator) == 'hello'
            pending = asyncio.create_task(anext(generator))
            await asyncio.sleep(0)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError): await pending
            assert stream.closed
    asyncio.run(run())

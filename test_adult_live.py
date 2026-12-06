import asyncio
from types import SimpleNamespace

import pytest

from adult_testing.live_audio import LiveAudio, adult_live_config, run_call


def test_adult_gate_refuses_server_and_missing_opt_in(monkeypatch):
    monkeypatch.setenv('HISN_ADULT_AI_TEST', '1')
    monkeypatch.setenv('GEMINI_API_KEY', 'fictional')
    monkeypatch.setenv('VERCEL', '1')
    with pytest.raises(RuntimeError):
        adult_live_config()
    monkeypatch.delenv('VERCEL')
    monkeypatch.delenv('HISN_ADULT_AI_TEST')
    with pytest.raises(RuntimeError):
        adult_live_config()


def test_interruption_discards_queued_audio_and_close_stops_streams():
    class Stream:
        stopped = False
        def stop(self): self.stopped = True
        def close(self): pass
    async def check():
        audio = LiveAudio(asyncio.get_running_loop())
        audio.input_stream, audio.output_stream = Stream(), Stream()
        audio.output.put_nowait(b'old audio')
        await audio.handle_response(SimpleNamespace(server_content=SimpleNamespace(interrupted=True, model_turn=None, turn_complete=False)))
        assert audio.output.empty()
        audio.close()
        assert audio.input_stream.stopped and audio.output_stream.stopped
    asyncio.run(check())


def test_audio_stream_sends_pcm_and_flushes_on_mute():
    async def check():
        audio = LiveAudio(asyncio.get_running_loop())
        sent = []
        class Session:
            async def send_realtime_input(self, **kwargs): sent.append(kwargs)
        types = SimpleNamespace(Blob=lambda **kwargs: kwargs)
        task = asyncio.create_task(audio.send(Session(), types))
        audio.input.put_nowait(b'\x01\x00')
        await asyncio.sleep(.03)
        audio.muted = True
        await asyncio.sleep(.25)
        audio.closed = True
        await task
        assert sent[0]['audio'] == {'data': b'\x01\x00', 'mime_type': 'audio/pcm;rate=16000'}
        assert {'audio_stream_end': True} in sent
    asyncio.run(check())


def test_playback_zero_fills_and_mute_discards_output():
    async def check():
        audio = LiveAudio(asyncio.get_running_loop())
        audio.output.put_nowait(b'\x01\x02')
        out = bytearray(4)
        audio.playback(out, 2, None, None)
        assert out == b'\x01\x02\x00\x00'
        audio.output.put_nowait(b'\x03\x04')
        audio.speaker_muted = True
        audio.playback(out, 2, None, None)
        assert out == b'\x00' * 4
    asyncio.run(check())


def test_call_opens_and_closes_mocked_devices_and_session(monkeypatch):
    import sys
    import threading
    genai = pytest.importorskip('google.genai')
    streams = []
    class Stream:
        def __init__(self, **kwargs):
            self.started = self.closed = False
            streams.append(self)
        def start(self): self.started = True
        def stop(self): self.started = False
        def close(self): self.closed = True
    class Session:
        async def send_realtime_input(self, **kwargs): pass
        async def receive(self):
            await asyncio.sleep(1)
            yield None
    class Context:
        exited = False
        async def __aenter__(self): return Session()
        async def __aexit__(self, *args): self.exited = True
    context = Context()
    monkeypatch.setenv('HISN_ADULT_AI_TEST', '1')
    monkeypatch.setenv('GEMINI_API_KEY', 'fictional')
    monkeypatch.delenv('VERCEL', raising=False)
    monkeypatch.setitem(sys.modules, 'sounddevice', SimpleNamespace(RawInputStream=Stream, RawOutputStream=Stream))
    monkeypatch.setattr(genai, 'Client', lambda **kwargs: SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=lambda **kwargs: context))))
    async def check():
        stop = threading.Event()
        async def finish():
            await asyncio.sleep(.05)
            stop.set()
        asyncio.create_task(finish())
        await run_call(stop, lambda *_: None, {})
    asyncio.run(check())
    assert len(streams) == 2 and all(stream.closed and not stream.started for stream in streams)
    assert context.exited

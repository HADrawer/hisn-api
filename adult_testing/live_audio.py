"""Local adult-developer Gemini Live experiment; not imported by the HISN API.

Audio is streamed to Google only after the developer explicitly starts a call.
Never use this tool with children or child data. No audio is written to disk.
"""
import asyncio
import os
import queue
import threading
import time
from array import array


def adult_live_config():
    if os.getenv('VERCEL') or os.getenv('FIRASAH_ENV') == 'production' or os.getenv('HISN_ADULT_AI_TEST') != '1':
        raise RuntimeError('Adult developer testing is disabled')
    key = os.getenv('GEMINI_API_KEY', '')
    if not key:
        raise RuntimeError('GEMINI_API_KEY is not configured')
    return key, os.getenv('HISN_GEMINI_LIVE_MODEL', 'gemini-4-live')


class LiveAudio:
    def __init__(self, loop, emit=lambda *_: None):
        self.loop, self.emit = loop, emit
        self.input = asyncio.Queue(maxsize=12)
        self.output = queue.Queue(maxsize=50)
        self.input_stream = self.output_stream = None
        self.muted = self.speaker_muted = False
        self.closed = False
        self._remaining = b''
        self._lock = threading.Lock()

    def _enqueue_input(self, data):
        if not self.closed and not self.input.full():
            self.input.put_nowait(data)

    def capture(self, indata, frames, timing, status):
        if self.closed or self.muted:
            return
        pcm = bytes(indata)
        samples = array('h', pcm)
        level = min(1.0, max((abs(n) for n in samples), default=0) / 32768)
        self.emit('level', level)
        self.loop.call_soon_threadsafe(self._enqueue_input, pcm)

    def playback(self, outdata, frames, timing, status):
        with self._lock:
            wanted = len(outdata)
            while len(self._remaining) < wanted:
                try:
                    self._remaining += self.output.get_nowait()
                except queue.Empty:
                    break
            data, self._remaining = self._remaining[:wanted], self._remaining[wanted:]
            if self.speaker_muted:
                data = b''
            outdata[:] = data.ljust(wanted, b'\x00')

    def clear_playback(self):
        with self._lock:
            self._remaining = b''
            while True:
                try: self.output.get_nowait()
                except queue.Empty: break

    async def handle_response(self, response):
        content = getattr(response, 'server_content', None)
        if not content:
            return
        if getattr(content, 'interrupted', False):
            self.clear_playback()
            self.emit('state', 'Listening (interrupted)')
        turn = getattr(content, 'model_turn', None)
        for part in getattr(turn, 'parts', []) or []:
            inline = getattr(part, 'inline_data', None)
            data = getattr(inline, 'data', None)
            if data and not self.output.full():
                self.output.put_nowait(data)
                self.emit('state', 'Speaking')
        if getattr(content, 'turn_complete', False):
            self.emit('state', 'Listening')

    async def send(self, session, types):
        previous_mute = False
        while not self.closed:
            if self.muted and not previous_mute:
                await session.send_realtime_input(audio_stream_end=True)
            previous_mute = self.muted
            try:
                data = await asyncio.wait_for(self.input.get(), timeout=.2)
            except asyncio.TimeoutError:
                continue
            if not self.muted:
                await session.send_realtime_input(audio=types.Blob(data=data, mime_type='audio/pcm;rate=16000'))

    async def receive(self, session):
        while not self.closed:
            async for response in session.receive():
                await self.handle_response(response)

    def close(self):
        self.closed = True
        for stream in (self.input_stream, self.output_stream):
            if stream is not None:
                stream.stop()
                stream.close()
        self.clear_playback()


async def run_call(stop, emit, holder):
    key, model = adult_live_config()
    from google import genai
    from google.genai import types
    import sounddevice as sd
    audio = LiveAudio(asyncio.get_running_loop(), emit)
    holder['audio'] = audio
    client = genai.Client(api_key=key, http_options={'api_version': 'v1beta'})
    emit('state', 'Connecting')
    try:
        async with client.aio.live.connect(model=model, config={'response_modalities':['AUDIO'],
                'system_instruction':'Adult developer test only. Respond in the language spoken by the user.'}) as session:
            if stop.is_set():
                return
            audio.input_stream = sd.RawInputStream(samplerate=16000, channels=1, dtype='int16', blocksize=1024, callback=audio.capture)
            audio.output_stream = sd.RawOutputStream(samplerate=24000, channels=1, dtype='int16', blocksize=1024, callback=audio.playback)
            audio.output_stream.start()
            audio.input_stream.start()
            emit('state', 'Listening')
            send = asyncio.create_task(audio.send(session, types))
            receive = asyncio.create_task(audio.receive(session))
            try:
                while not stop.is_set():
                    if send.done() or receive.done():
                        for task in (send, receive):
                            if task.done(): task.result()
                        raise RuntimeError('Connection closed')
                    await asyncio.sleep(.1)
            finally:
                send.cancel()
                receive.cancel()
                await asyncio.gather(send, receive, return_exceptions=True)
    finally:
        audio.close()
        holder.pop('audio', None)
        emit('state', 'Ended')


def main():
    import tkinter as tk
    from tkinter import messagebox
    adult_live_config()  # Fail before opening microphone or connecting.
    root = tk.Tk()
    root.title('HISN — adult developer audio test only')
    root.geometry('540x300')
    state, timer = tk.StringVar(value='Not connected'), tk.StringVar(value='00:00')
    level = tk.DoubleVar(value=0)
    events, stop, holder = queue.Queue(), threading.Event(), {}
    started = [None]
    tk.Label(root, text='Adult developer testing only — do not use child data').pack(pady=8)
    tk.Label(root, textvariable=state, font=('Arial', 16)).pack()
    tk.Label(root, textvariable=timer).pack()
    meter = tk.Canvas(root, width=400, height=50, bg='#F7FCF8', highlightthickness=0)
    meter.pack(pady=8)
    def emit(kind, value): events.put((kind, value))
    def worker():
        try: asyncio.run(asyncio.wait_for(run_call(stop, emit, holder), timeout=600))
        except Exception: emit('error', 'Connection or audio device unavailable. Check configuration and retry.')
    def start():
        if holder.get('thread') and holder['thread'].is_alive(): return
        stop.clear()
        started[0] = time.monotonic()
        holder['thread'] = threading.Thread(target=worker, daemon=True)
        holder['thread'].start()
    def end(): stop.set()
    def toggle(name, variable, on_text, off_text):
        audio = holder.get('audio')
        if audio:
            setattr(audio, name, not getattr(audio, name))
            variable.set(on_text if getattr(audio, name) else off_text)
    buttons = tk.Frame(root); buttons.pack(pady=8)
    mic_text, speaker_text = tk.StringVar(value='Mute microphone'), tk.StringVar(value='Mute speaker')
    for label, callback in [('Start', start), ('End', end)]:
        tk.Button(buttons, text=label, command=callback).pack(side='left', padx=4)
    tk.Button(buttons, textvariable=mic_text, command=lambda: toggle('muted', mic_text, 'Unmute microphone', 'Mute microphone')).pack(side='left', padx=4)
    tk.Button(buttons, textvariable=speaker_text, command=lambda: toggle('speaker_muted', speaker_text, 'Unmute speaker', 'Mute speaker')).pack(side='left', padx=4)
    def tick():
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == 'state': state.set(value)
                elif kind == 'level': level.set(value)
                elif kind == 'error': state.set(value)
        except queue.Empty: pass
        meter.delete('all')
        meter.create_rectangle(0, 10, int(400 * level.get()), 40, fill='#45AE83', outline='')
        level.set(level.get() * .7)
        if started[0] and not stop.is_set():
            seconds = int(time.monotonic() - started[0]); timer.set(f'{seconds // 60:02}:{seconds % 60:02}')
        root.after(100, tick)
    def shutdown():
        stop.set()
        root.destroy()
    root.protocol('WM_DELETE_WINDOW', shutdown)
    tick(); root.mainloop()


if __name__ == '__main__':
    main()

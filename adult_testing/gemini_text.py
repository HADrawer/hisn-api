"""Standalone adult developer text experiment; never mounted in HISN.

This module is disabled on Vercel and requires an explicit local opt-in.
Do not send child data or connect this to the child-facing application.
"""
import asyncio
import json
import os
import sys
from typing import AsyncIterator
import httpx

MODEL = 'gemini-3.1-flash-lite'
URL = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:streamGenerateContent'


class ProviderError(Exception):
    pass


class AdultGeminiText:
    def __init__(self, key: str, client: httpx.AsyncClient):
        self._key = key
        self._client = client

    async def stream(self, turns: list[tuple[str, str]]) -> AsyncIterator[str]:
        if not turns or len(turns) > 20 or sum(len(text) for _, text in turns) > 12000:
            raise ValueError('Invalid conversation size')
        if any(role not in ('user', 'model') or not isinstance(text, str) or not text.strip() for role, text in turns):
            raise ValueError('Invalid conversation')
        if turns[-1][0] != 'user':
            raise ValueError('The last turn must be a user message')
        payload = {'contents':[{'role':role, 'parts':[{'text':text}]} for role, text in turns],
                   'systemInstruction':{'parts':[{'text':'You are an AI system for adult developer testing. Be accurate, avoid sensitive data, and respond in the user’s language.'}]},
                   'safetySettings':[{'category':category, 'threshold':'BLOCK_MEDIUM_AND_ABOVE'} for category in (
                       'HARM_CATEGORY_HARASSMENT', 'HARM_CATEGORY_HATE_SPEECH',
                       'HARM_CATEGORY_SEXUALLY_EXPLICIT', 'HARM_CATEGORY_DANGEROUS_CONTENT')]}
        try:
            async with self._client.stream('POST', URL, params={'alt':'sse'},
                    headers={'x-goog-api-key':self._key}, json=payload, timeout=30) as response:
                if response.status_code != 200:
                    raise ProviderError('AI service unavailable')
                async for line in response.aiter_lines():
                    if not line.startswith('data:'):
                        continue
                    body = json.loads(line[5:].strip())
                    if body.get('promptFeedback', {}).get('blockReason'):
                        raise ProviderError('AI response blocked')
                    for candidate in body.get('candidates', []):
                        if candidate.get('finishReason') in ('SAFETY', 'RECITATION', 'BLOCKLIST', 'PROHIBITED_CONTENT'):
                            raise ProviderError('AI response blocked')
                        for part in candidate.get('content', {}).get('parts', []):
                            if isinstance(part.get('text'), str):
                                yield part['text']
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise ProviderError('AI service unavailable') from None


def adult_provider(*, client: httpx.AsyncClient) -> AdultGeminiText:
    if os.getenv('VERCEL') or os.getenv('FIRASAH_ENV') == 'production' or os.getenv('HISN_ADULT_AI_TEST') != '1':
        raise RuntimeError('Adult developer testing is disabled')
    key = os.getenv('GEMINI_API_KEY', '')
    if not key:
        raise RuntimeError('Adult developer provider is not configured')
    return AdultGeminiText(key, client)


async def _cli():
    # stdin is explicitly supplied by an adult developer, never the app.
    text = sys.stdin.read(12001)
    async with httpx.AsyncClient() as client:
        async for chunk in adult_provider(client=client).stream([('user', text)]):
            print(chunk, end='', flush=True)


if __name__ == '__main__':
    try:
        asyncio.run(_cli())
    except (ProviderError, RuntimeError, ValueError):
        print('Adult developer test unavailable.', file=sys.stderr)
        raise SystemExit(1)

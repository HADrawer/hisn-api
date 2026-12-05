"""Local adult-developer console; never mounted in HISN or deployed on Vercel."""
import argparse
import asyncio
import sys
import httpx
from .gemini_text import ProviderError, adult_provider


async def conversation(provider, read_line, write, *, language='en'):
    turns = []
    ar = language == 'ar'
    write('اختبار للمطورين البالغين فقط. لا تدخل بيانات أطفال.\n' if ar else
          'Adult-developer testing only. Do not enter child data.\n')
    for _ in range(10):
        try:
            message = read_line('أنت: ' if ar else 'You: ').strip()
        except (EOFError, KeyboardInterrupt):
            return
        if message == '/quit':
            return
        if not message:
            continue
        turns.append(('user', message))
        write('جاري الاتصال...\n' if ar else 'Connecting...\n')
        parts = []
        try:
            async for chunk in provider.stream(turns):
                parts.append(chunk)
                write(chunk)
            if not parts:
                raise ProviderError('Empty response')
        except (ProviderError, ValueError):
            turns.pop()
            write('\nالخدمة غير متاحة. حاول مجدداً.\n' if ar else '\nAI service unavailable. Please retry.\n')
            continue
        turns.append(('model', ''.join(parts)))
        write('\n')
    write('انتهى حد المحادثة التجريبية.\n' if ar else 'Developer test session limit reached.\n')


async def _main(language):
    async with httpx.AsyncClient() as client:
        await conversation(adult_provider(client=client), input, lambda value: print(value, end='', flush=True), language=language)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Local adult-only Gemini test; never use child data.')
    parser.add_argument('--language', choices=('ar', 'en'), default='en')
    args = parser.parse_args()
    try:
        asyncio.run(_main(args.language))
    except (RuntimeError, KeyboardInterrupt):
        print('\nDeveloper test unavailable or cancelled.', file=sys.stderr)
        raise SystemExit(1)

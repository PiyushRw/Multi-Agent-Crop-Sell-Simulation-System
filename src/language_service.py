"""Server-side structured extraction. This module never exposes a credential to Streamlit."""
import json
import os
import re
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_MODEL = 'gemini-3.1-flash-lite'


def configured_completion(dotenv_path: Path | None = None):
    """Return a JSON completion callable, or None if explicitly offline."""
    enabled = os.environ.get('CROP_LLM_ENABLED')
    values = {}
    if dotenv_path is not None and enabled != '0':
        from dotenv import dotenv_values
        values = dotenv_values(dotenv_path)
    if (enabled if enabled is not None else values.get('CROP_LLM_ENABLED')) != '1':
        return None
    key = (os.environ.get('GEMINI_API_KEY') or values.get('GEMINI_API_KEY') or '').strip()
    model = os.environ.get('CROP_GEMINI_MODEL') or values.get('CROP_GEMINI_MODEL') or DEFAULT_MODEL

    def complete(prompt: str) -> str:
        if not key or not re.fullmatch(r'gemini-[a-z0-9.-]+', model):
            raise RuntimeError('Language service is not configured.')
        payload = {'contents': [{'parts': [{'text': prompt}]}],
                   'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0,
                                        'maxOutputTokens': 1024}}
        request = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                          data=json.dumps(payload).encode('utf-8'), method='POST',
                          headers={'x-goog-api-key': key, 'Content-Type': 'application/json'})
        for attempt in range(2):
            try:
                with urlopen(request, timeout=14) as response:
                    data = json.loads(response.read(65536))
                parts = data['candidates'][0]['content']['parts']
                return ''.join(part.get('text', '') for part in parts if not part.get('thought'))
            except HTTPError as exc:
                if attempt or exc.code not in (429, 503):
                    raise RuntimeError(f'Language service HTTP {exc.code}.') from None
            except (TimeoutError, URLError) as exc:
                if attempt or (isinstance(exc, URLError) and not isinstance(exc.reason, TimeoutError)):
                    raise RuntimeError('Language service connection unavailable.') from None
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                raise RuntimeError('Language service did not return a usable result.') from None
            sleep(.4)
        raise RuntimeError('Language service unavailable.')

    return complete

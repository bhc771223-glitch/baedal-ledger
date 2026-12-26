"""edge-tts 음성 생성 (문장별, 캐시 재사용)."""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

VOICES = {
    "선희 (여성, 밝고 또렷함)": "ko-KR-SunHiNeural",
    "인준 (남성, 차분함)": "ko-KR-InJoonNeural",
    "현수 (남성, 자연스러움)": "ko-KR-HyunsuMultilingualNeural",
}


class TTSError(RuntimeError):
    pass


def synthesize(text: str, voice: str, rate: int, cache: Path) -> Path:
    key = hashlib.sha256(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    out = cache / f"tts_{key}.mp3"
    if out.exists():
        return out
    tmp = out.with_suffix(".part")
    try:
        import aiohttp
        import edge_tts
    except ImportError as e:
        raise TTSError("edge-tts 패키지가 없습니다. `pip install -r requirements.txt`를 실행하세요.") from e
    try:
        asyncio.run(edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", max_retries=3).save(str(tmp)))
    except (edge_tts.exceptions.EdgeTTSException, aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
        raise TTSError(
            f"음성 생성에 실패했습니다. 인터넷 연결을 확인하고 다시 시도하세요. "
            f"계속되면 `pip install -U edge-tts`로 업데이트하세요.\n\n문장: {text}\n원인: {type(e).__name__}: {e}"
        ) from e
    tmp.replace(out)
    return out

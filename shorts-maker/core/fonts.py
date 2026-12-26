"""한글 폰트 자동 탐색과 검증."""
from __future__ import annotations

import os
from pathlib import Path

from PIL import ImageFont

_NAMES = [
    "malgunbd.ttf", "NanumGothicBold.ttf", "NanumGothic-Bold.ttf", "NanumGothicExtraBold.ttf",
    "NanumSquareB.ttf", "malgun.ttf", "NanumGothic.ttf", "NanumGothic-Regular.ttf",
]


def _dirs() -> list[Path]:
    dirs = [Path(__file__).resolve().parent.parent / "fonts", Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
    if local := os.environ.get("LOCALAPPDATA"):  # '현재 사용자용'으로 설치한 폰트
        dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return dirs + [Path("/usr/share/fonts/truetype/nanum"), Path.home() / "Library/Fonts"]


def find_font() -> str:
    for name in _NAMES:
        for d in _dirs():
            if (d / name).is_file():
                return str(d / name)
    return ""


def check_font(path: str) -> str:
    """문제가 있으면 한국어 메시지, 정상이면 빈 문자열."""
    if not path:
        return "한글 폰트를 찾지 못했습니다. 폰트 파일(.ttf/.otf) 경로를 직접 입력하세요."
    if not Path(path).is_file():
        return f"폰트 파일이 없습니다: {path}"
    try:
        font = ImageFont.truetype(path, 40)
        glyphs = {bytes(font.getmask(ch)) for ch in "한글뷁"}
        missing = bytes(font.getmask("\U0010fffd"))
    except (OSError, ValueError):
        return "폰트 파일을 열 수 없습니다. .ttf / .otf / .ttc 파일인지 확인하세요."
    if len(glyphs) < 3 or missing in glyphs:  # 없는 글자는 모두 같은 □로 그려진다
        return "이 폰트에는 한글이 없어 자막이 □로 깨집니다. 다른 폰트를 선택하세요."
    return ""

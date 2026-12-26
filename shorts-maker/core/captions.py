"""자막·안내 문구를 투명 PNG로 그린다.

FFmpeg drawtext 대신 PNG를 쓰는 이유: Windows 경로 이스케이프 문제와 한글 깨짐이 생기지 않는다.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
MAX_W = 900  # 쇼츠 오른쪽 버튼 영역을 피한 자막 최대 폭

BADGE_TOP, BADGE_BOTTOM, BADGE_AREA = 190, 1540, 90  # 대가성 안내의 y 위치와 확보할 높이


@dataclass(frozen=True)
class Preset:
    accents: tuple[str, str, str]  # 변형별 포인트 색
    look: str                      # bar | outline | card | block
    hook_y: int                    # 훅(첫 컷) 자막 중심 y
    body_y: int                    # 본문 자막 중심 y
    zoom: float                    # Ken Burns 확대 폭
    tint: str                      # 배경 색조


# 쇼츠 화면 하단(약 y>1540)은 제목·채널명이 덮으므로 그 위에 배치한다.
PRESETS = {
    "문제해결형": Preset(("#FF5A4F", "#FF9F1C", "#3DA9FC"), "bar", 1330, 1400, 0.12, "#1B1F2A"),
    "가성비비교형": Preset(("#FFE14D", "#7CFFB2", "#7FE7FF"), "outline", 420, 1400, 0.10, "#10241C"),
    "실사용팁형": Preset(("#12A150", "#2563EB", "#C2410C"), "card", 1360, 1420, 0.08, "#EDE7DB"),
    "깜짝발견형": Preset(("#E11D74", "#7C3AED", "#D9480F"), "block", 440, 1380, 0.16, "#241433"),
}

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u20E3]")


def clean(text: str) -> str:
    """폰트에 없는 이모지는 □로 깨지므로 제거한다."""
    return " ".join(_EMOJI.sub("", text).split())


def chunk(text: str, limit: int = 26) -> list[str]:
    """긴 문장을 비슷한 길이의 자막 조각으로 나눈다."""
    words = clean(text).split()
    n = math.ceil(len(" ".join(words)) / limit)
    out, cur = [], ""
    target = len(" ".join(words)) / max(1, n)
    for w in words:
        if cur and len(out) < n - 1 and len(cur) + len(w) / 2 >= target:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if font.getlength(trial) <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = word
        while font.getlength(cur) > width:  # 띄어쓰기 없는 긴 단어는 글자 단위로 자른다
            k = next(i for i in range(len(cur), 0, -1) if i == 1 or font.getlength(cur[:i]) <= width)
            lines.append(cur[:k])
            cur = cur[k:]
            if not cur:
                break
    return lines + ([cur] if cur else [])


def _balanced(text: str, font: ImageFont.FreeTypeFont) -> list[str]:
    """줄 수는 그대로 두고 폭을 줄여, 마지막 줄에 한 단어만 남는 것을 막는다."""
    width = MAX_W - 80
    lines = _wrap(text, font, width)
    while width > 240:
        width -= 20
        trial = _wrap(text, font, width)
        if len(trial) > len(lines) or any(font.getlength(x) > width for x in trial):
            break
        lines = trial
    return lines


def _on_accent(hex_color: str) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#FFFFFF"


def caption(text: str, font_path: str, preset: Preset, variant: int, hook: bool, badge_pos: str,
            out: Path) -> tuple[int, int]:
    """자막 PNG를 저장하고 (x, y) 배치 좌표를 돌려준다."""
    accent = preset.accents[variant % 3]
    size = 88 if hook else 72
    while True:
        font = ImageFont.truetype(font_path, size)
        lines = _balanced(text, font)
        if len(lines) <= 2 or size <= (68 if hook else 52):
            break
        size -= 4
    lh = int(size * 1.32)
    tw = int(max(font.getlength(x) for x in lines))
    px, py = 40, 28
    w, h = tw + px * 2, lh * len(lines) + py * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    fg, stroke, stroke_fill = "#FFFFFF", 0, "#000000"
    if preset.look == "bar":
        d.rounded_rectangle((0, 0, w - 1, h - 1), 18, fill=(12, 14, 20, 215))
        d.rounded_rectangle((0, 0, 14, h - 1), 7, fill=accent)
        if hook:
            fg = accent
    elif preset.look == "outline":
        stroke, fg = 9, accent if hook else "#FFFFFF"
    elif preset.look == "card":
        d.rounded_rectangle((0, 0, w - 1, h - 1), 30, fill=accent if hook else (255, 255, 255, 240))
        fg = _on_accent(accent) if hook else "#1A1A1A"
        if not hook:
            d.rounded_rectangle((px, h - 16, w - px, h - 9), 3, fill=accent)
    else:  # block: 줄마다 색 블록
        for i, line in enumerate(lines):
            lw = int(font.getlength(line))
            x0, y0 = (w - lw) // 2 - 22, py + i * lh
            d.rectangle((x0, y0, x0 + lw + 44, y0 + lh), fill=accent if hook else (18, 10, 28, 225))
        fg = _on_accent(accent) if hook else "#FFFFFF"

    for i, line in enumerate(lines):
        # 가성비비교형 본문은 마지막 줄을 포인트 색으로 강조
        color = accent if preset.look == "outline" and i == len(lines) - 1 else fg
        d.text((w // 2, py + i * lh + lh // 2), line, font=font, fill=color, anchor="mm",
               stroke_width=stroke, stroke_fill=stroke_fill)
    img.save(out)
    # 오른쪽 버튼을 피해 살짝 왼쪽(중심 x=510)에 둔다.
    y = (preset.hook_y if hook else preset.body_y) - h // 2
    # 대가성 안내를 가리지 않도록 안내 영역 밖으로 밀어낸다.
    if badge_pos == "상단":
        y = max(y, BADGE_TOP + BADGE_AREA)
    else:
        y = min(y, BADGE_BOTTOM - 20 - h)
    return max(30, 510 - w // 2), y


def badge(text: str, font_path: str, pos: str, out: Path) -> tuple[int, int]:
    """영상 내내 표시되는 대가성 안내."""
    size = 38
    font = ImageFont.truetype(font_path, size)
    while font.getlength(text) > MAX_W - 48 and size > 26:
        size -= 2
        font = ImageFont.truetype(font_path, size)
    w, h = int(font.getlength(text)) + 48, size + 30
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=(0, 0, 0, 185))
    d.text((w // 2, h // 2), text, font=font, fill="#FFFFFF", anchor="mm")
    img.save(out)
    return 510 - w // 2, BADGE_TOP if pos == "상단" else BADGE_BOTTOM

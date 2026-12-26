"""실행: python -m pytest tests   (인터넷·FFmpeg 없이 동작)"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import captions, fonts, info, projects, render, script  # noqa: E402

P = dict(projects.DEFAULTS, name="접이식 거치대", price="29900", benefits="높이 조절\n두께 3cm\n1.2kg",
         target="자취생", link="https://link.coupang.com/a/x", titles=["a", "b", "c"], hashtags=["#a"])


def test_disclosure_is_first_and_once():
    for body in ("", "본문", f"본문 {info.DISCLOSURE} 끝"):
        out = info.with_disclosure(body)
        assert out.startswith(info.DISCLOSURE) and out.count(info.DISCLOSURE) == 1
    d = info.build_info(P)
    info.info_text(d)
    for key in ("description", "comment"):
        with pytest.raises(ValueError):
            info.info_text(d | {key: "문구 없음"})


@pytest.mark.parametrize("text", ["링크 클릭 부탁드려요", "무조건 사세요", "지금 세일 중입니다", "구독 부탁드립니다",
                                  "최저가 보장", "직접 써보니 좋아요", "업계 1위", "지금 바로 구매하세요"])
def test_risky_phrases_warn(text):
    assert script.check_text(text)


@pytest.mark.parametrize("text", ["구매 전 확인해 주세요", "반드시 사이즈를 확인하세요", "생일 등 기념일에", "지금 바로 사용할 수 있습니다"])
def test_normal_phrases_do_not_warn(text):
    assert not script.check_text(text)


@pytest.mark.parametrize("style", script.STYLES)
@pytest.mark.parametrize("extra", [{}, {"price": "", "target": ""}])
def test_drafts_are_clean(style, extra):
    p = P | {"style": style} | extra
    for seed in range(10):
        text = script.draft_script(p, seed)
        assert "{" not in text and not script.check_text(text)
    titles = script.draft_titles(p)
    assert len(set(titles)) == 3 and all(t.strip() and "{" not in t for t in titles)
    assert len(script.normalize_tags([], p)) == 5


def test_split_cuts():
    assert script.split_cuts("훅\n\n---\n- 둘") == ["훅", "둘"]
    assert len(script.split_cuts("가" * 30 + ". " + "나" * 31 + "! 끝입니다.")) == 3


def test_price():
    assert [script.format_price(x) for x in ("29900", "29,900원", "3만원대", "")] == ["29,900원", "29,900원", "3만원대", ""]


def test_fit_keeps_25_to_45_seconds():
    for speech in ([2.0] * 9, [3.0] * 9, [4.8] * 9):
        tempo, extra = render.fit(speech)
        total = sum(speech) / tempo + len(speech) * (render.LEAD + render.TAIL + extra)
        assert 25 <= total <= 45
    for speech in ([1.0] * 3, [6.0] * 12):
        with pytest.raises(render.RenderError):
            render.fit(speech)


def test_plan_uses_all_images():
    assert sum(render.plan_shots([90] * 5, 9)) >= 9


def test_safe_name():
    assert projects.safe_name('거치대: A/B?. ') == "거치대_AB"
    assert projects.safe_name("///") == "상품"


def test_save_and_load(tmp_path):
    assets = [{"name": "b.png", "data": b"2"}, {"name": "a.mp4", "data": b"1"}]
    projects.save(tmp_path, P, assets)
    assert projects.load(tmp_path) == (P, assets)
    projects.save(tmp_path, P, assets[1:])
    assert len(list((tmp_path / "assets").iterdir())) == 1


@pytest.mark.parametrize("style", script.STYLES)
@pytest.mark.parametrize("pos", ["상단", "하단"])
def test_caption_never_covers_badge(tmp_path, style, pos):
    font = fonts.find_font()
    if not font:
        pytest.skip("한글 폰트 없음")
    from PIL import Image
    _, by = captions.badge("제휴 링크 포함", font, pos, tmp_path / "b.png")
    bh = Image.open(tmp_path / "b.png").height
    for hook in (True, False):
        _, y = captions.caption("아주 긴 문장이라서 여러 줄로 나뉘는 자막 문장입니다 정말로", font, captions.PRESETS[style], 0,
                                hook, pos, tmp_path / "c.png")
        h = Image.open(tmp_path / "c.png").height
        assert y >= by + bh or y + h <= by

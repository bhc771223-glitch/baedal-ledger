"""대본: 훅 스타일, 기본 초안, 컷 분리, 표현 점검, (선택) Claude 자동 생성."""
from __future__ import annotations

import os
import random
import re

STYLES = ["문제해결형", "가성비비교형", "실사용팁형", "깜짝발견형"]

MIN_SEC, MAX_SEC = 25.0, 45.0

_HOOKS = {
    "문제해결형": [
        "{t}, 아직도 그대로 참고 계신가요?",
        "이 불편함, 생각보다 간단히 줄일 수 있습니다.",
        "매번 같은 문제로 번거로우셨다면 잠깐 보세요.",
    ],
    "가성비비교형": [
        "{p}, 이 구성이면 어떤지 따져봤습니다.",
        "비싼 제품과 고민 중이라면 이것부터 비교해 보세요.",
        "가격만 보지 말고, 이 기준으로 비교해 보세요.",
    ],
    "실사용팁형": [
        "이런 제품, 고르기 전에 이것만은 확인하세요.",
        "같은 제품도 이렇게 쓰면 활용도가 달라집니다.",
        "사기 전에 알아두면 좋은 포인트를 정리했습니다.",
    ],
    "깜짝발견형": [
        "이런 제품도 있다는 것, 알고 계셨나요?",
        "잠깐, 이런 방식도 있었네요.",
        "처음 보면 조금 의외인 제품을 가져왔습니다.",
    ],
}
_BRIDGE = {
    "문제해결형": "오늘 정리해 볼 제품은 {n}입니다.",
    "가성비비교형": "비교해 볼 제품은 {n}입니다.",
    "실사용팁형": "예시로 볼 제품은 {n}입니다.",
    "깜짝발견형": "바로 {n}입니다.",
}
_ORDER = {
    "문제해결형": ["첫 번째, {b}.", "두 번째, {b}.", "세 번째, {b}.", "네 번째, {b}.", "다섯 번째, {b}."],
    "가성비비교형": ["비교 포인트 하나, {b}.", "둘, {b}.", "셋, {b}.", "넷, {b}.", "다섯, {b}."],
    "실사용팁형": ["먼저 볼 것은, {b}.", "다음은, {b}.", "그리고, {b}.", "또 하나, {b}.", "마지막으로, {b}."],
    "깜짝발견형": ["눈에 띄는 점은, {b}.", "게다가, {b}.", "그리고, {b}.", "여기에, {b}.", "하나 더, {b}."],
}
_TITLES = {
    "문제해결형": ["{t} 고민이라면? {n} 핵심 정리", "{n}, 이런 불편을 줄여줍니다", "{n} 구매 전 꼭 볼 {k}가지"],
    "가성비비교형": ["{n} 가성비, 이 기준으로 비교하세요", "{p} {n}, 구성은 어떨까?", "{n} 사기 전 비교 포인트 {k}가지"],
    "실사용팁형": ["{n} 고를 때 확인할 {k}가지", "{n} 활용 팁 짧게 정리", "{t}을 위한 {n} 체크포인트"],
    "깜짝발견형": ["이런 제품도 있었네요, {n}", "{n}, 의외의 포인트 {k}가지", "{t}이라면 알아둘 만한 {n}"],
}


def format_price(price: str) -> str:
    """'29900' → '29,900원'. 숫자가 아닌 표현('3만원대')은 그대로 둔다."""
    s = price.strip()
    digits = s.replace(",", "").removesuffix("원").strip()
    return f"{int(digits):,}원" if digits.isascii() and digits.isdigit() else s


def split_lines(text: str) -> list[str]:
    return [x.strip(" \t-•·*") for x in text.splitlines() if x.strip(" \t-•·*")]


def split_cuts(script: str) -> list[str]:
    """줄 하나 = 컷 하나. 긴 문단을 통째로 붙여넣었으면 문장 단위로 나눈다."""
    cuts: list[str] = []
    for line in split_lines(script):
        if len(line) > 60:
            cuts += [s for s in re.split(r"(?<=[.!?。])\s+", line) if s]
        else:
            cuts.append(line)
    # 글자가 하나도 없는 줄("...", "---")은 음성을 만들 수 없으므로 뺀다.
    return [c for c in cuts if re.search(r"[0-9A-Za-z가-힣]", c)]


def draft_script(p: dict, seed: int | None = None) -> str:
    """API 없이 입력값만으로 만드는 초안. 입력하지 않은 사실은 지어내지 않는다."""
    style = p["style"]
    rng = random.Random(seed)
    price = format_price(p["price"])
    ctx = {"n": p["name"].strip(), "p": price, "t": p["target"].strip()}
    hooks = [h for h in _HOOKS[style]
             if not ("{t}" in h and (not ctx["t"] or len(ctx["t"]) > 20)) and not ("{p}" in h and not price)]
    out = [rng.choice(hooks).format(**ctx), _BRIDGE[style].format(**ctx)]
    for tpl, b in zip(_ORDER[style], split_lines(p["benefits"])):
        out.append(tpl.format(b=b.rstrip(".!")))
    if ctx["t"]:
        out.append(f"이런 분께 맞습니다. {ctx['t'].rstrip('.')}.")
    if price:
        out.append(f"영상 제작 시점 가격은 {price}이며, 변동될 수 있습니다.")
    out.append("구매 전에는 상세 페이지에서 옵션과 후기를 꼭 확인하세요.")
    return "\n".join(out)


def draft_titles(p: dict) -> list[str]:
    ctx = {
        "n": p["name"].strip(),
        "p": format_price(p["price"]),
        "t": p["target"].strip() if len(p["target"].strip()) <= 20 else "",
        "k": max(1, len(split_lines(p["benefits"]))),
    }
    fallback = iter([f"{ctx['n']} 핵심만 짧게 정리", f"{ctx['n']} 구매 전 체크포인트", f"{ctx['n']} 어떤 제품일까?"])
    out = []
    for tpl in _TITLES[p["style"]]:
        missing = ("{t}" in tpl and not ctx["t"]) or ("{p}" in tpl and not ctx["p"])
        out.append(next(fallback) if missing else tpl.format(**ctx))
    return [t[:100] for t in out]


def normalize_tags(tags: list[str], p: dict) -> list[str]:
    """해시태그를 정확히 5개로 맞춘다."""
    style_tag = {"문제해결형": "생활꿀템", "가성비비교형": "가성비템", "실사용팁형": "쇼핑팁", "깜짝발견형": "신기한제품"}
    pool = [*tags, p["name"], style_tag[p["style"]], "쿠팡파트너스", "제품추천", "쇼츠", "생활용품", "쇼핑정보"]
    out: list[str] = []
    for t in pool:
        t = re.sub(r"[^0-9A-Za-z가-힣_]", "", t)[:30]
        if t and not t.isdigit() and f"#{t}" not in out:
            out.append(f"#{t}")
    return out[:5]


def estimate_seconds(cuts: list[str], rate: int) -> float:
    """음성 생성 전의 대략적인 길이(초당 약 5.5글자 기준)."""
    chars = sum(len(re.sub(r"[\s.,!?]", "", c)) for c in cuts)
    return chars / 5.5 / (1 + rate / 100) + 0.45 * len(cuts)


# ---------------------------------------------------------------- 표현 점검
_RULES: list[tuple[str, str]] = [
    (r"(클릭|구독|좋아요)[^.!?\n]{0,8}(부탁|눌러|해\s*주세요)|(링크|구매)[^.!?\n]{0,4}부탁|구매\s*해\s*주세요", "클릭·구매 구걸로 보일 수 있습니다."),
    (r"링크.{0,6}(클릭|누르|눌러)|지금\s*(바로|당장)\s*(클릭|구매|사세|사야)", "클릭·구매를 재촉하는 표현입니다."),
    (r"무조건|반드시\s*(사세|사야|구매)|꼭\s*사세요|안\s*사면\s*(손해|후회)", "구매를 강요하거나 단정하는 표현입니다."),
    (r"(세일|할인|특가|이벤트|행사)\s*(중|진행)|오늘만|마감\s*임박|품절\s*임박|한정\s*수량|역대급\s*(할인|특가)|반값",
     "시점에 따라 허위가 될 수 있는 할인·한정 표현입니다."),
    (r"최저가|제일\s*싼|가장\s*(싼|저렴)", "객관적 근거 없이 쓸 수 없는 최저가 표현입니다."),
    (r"최고의|(?<!\d)1위|(?<![가-힣])일등|업계\s*최초|세계\s*최초|유일(한|하게)|완벽(한|하게|히)|100\s*(%|퍼센트)|인생템|끝판왕|대박|미친\s*(가격|성능|가성비)",
     "근거가 필요한 최상급·과장 표현입니다."),
    (r"(완치|치료|예방\s*효과|부작용\s*(없|이\s*없)|살이?\s*빠|다이어트\s*효과|통증.{0,4}(사라|없어))",
     "의학적 효능으로 오인될 수 있는 표현입니다."),
    (r"(평생|영구|절대)\s*(보장|고장|안|사용)|효과\s*보장", "입증하기 어려운 보장 표현입니다."),
    (r"써\s*(봤|보니|본\s*결과)|사용해\s*(봤|보니|본\s*결과)|내돈내산|실사용\s*후기",
     "직접 사용한 경우에만 쓸 수 있습니다. 사용하지 않았다면 허위 후기입니다."),
]


def check_text(text: str) -> list[tuple[str, str]]:
    """(문제 표현, 이유) 목록. 규칙 기반이므로 최종 판단은 사람이 한다."""
    found: list[tuple[str, str]] = []
    for pattern, why in _RULES:
        for m in re.finditer(pattern, text):
            if (m.group(0), why) not in found:
                found.append((m.group(0), why))
    return found


# ---------------------------------------------------------------- Claude (선택)
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

_SYSTEM = """당신은 한국어 유튜브 쇼츠 제품 소개 대본 작가입니다. 다음을 지키세요.
- 사용자가 준 정보에 있는 사실만 씁니다. 성능 수치, 후기, 할인, 순위, 비교 결과를 지어내지 않습니다.
- 직접 사용해 본 것처럼 쓰지 않습니다.
- 과장(최고, 무조건, 100% 등), 할인·한정 표현, 클릭·구매·구독 요청을 쓰지 않습니다.
- 제작자가 제휴 수수료를 받는 콘텐츠이므로 중립적인 정보 전달 어조로 씁니다.
- lines는 음성으로 읽을 대본입니다. 첫 항목은 시선을 끄는 훅 한 문장이고, 한 항목은 자막 한 컷(15~40자)입니다.
  전체 7~10개 항목, 공백 제외 총 150~210자(약 30~38초)로 맞춥니다. 이모지와 해시태그는 넣지 않습니다.
- titles는 서로 접근이 다른 제목 3개(각 40자 이내), summary는 설명란용 핵심 요약 2~3문장,
  hashtags는 # 없이 5개입니다."""


class ScriptAPIError(RuntimeError):
    """화면에 그대로 보여줄 수 있는 한국어 오류."""


def generate_with_claude(p: dict, api_key: str) -> dict:
    try:
        import anthropic
        from pydantic import BaseModel, ValidationError
    except ImportError as e:
        raise ScriptAPIError("anthropic 패키지가 없습니다. `pip install anthropic` 후 다시 실행하세요.") from e

    class Draft(BaseModel):
        lines: list[str]
        titles: list[str]
        summary: str
        hashtags: list[str]

    user = (
        f"훅 스타일: {p['style']}\n상품명: {p['name']}\n가격: {format_price(p['price']) or '미입력'}\n"
        f"핵심 장점:\n{p['benefits']}\n추천 대상/상황: {p['target'] or '미입력'}"
    )
    try:
        res = anthropic.Anthropic(api_key=api_key, timeout=120).beta.messages.parse(
            model=CLAUDE_MODEL,
            max_tokens=16000,
            system=_SYSTEM,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "medium"},
            output_format=Draft,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # 안전 분류기가 오탐으로 거절하면 다른 모델이 이어받는다
        )
    except anthropic.AuthenticationError as e:
        raise ScriptAPIError("API 키가 올바르지 않습니다.") from e
    except anthropic.NotFoundError as e:
        raise ScriptAPIError(f"모델 '{CLAUDE_MODEL}'을 사용할 수 없습니다.") from e
    except anthropic.RateLimitError as e:
        raise ScriptAPIError("요청 한도를 넘었습니다. 잠시 후 다시 시도하세요.") from e
    except anthropic.APIStatusError as e:
        raise ScriptAPIError(f"Claude API 오류({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ScriptAPIError("Claude API에 연결하지 못했습니다. 인터넷 연결을 확인하세요.") from e
    except (ValidationError, ValueError) as e:
        raise ScriptAPIError("응답 형식이 올바르지 않습니다. 다시 시도하세요.") from e

    d = res.parsed_output
    if res.stop_reason != "end_turn" or d is None or not split_cuts("\n".join(d.lines)):
        raise ScriptAPIError(f"대본을 만들지 못했습니다(사유: {res.stop_reason}). 입력을 바꿔 다시 시도하세요.")
    titles = [t.strip()[:100] for t in d.titles if t.strip()][:3]
    titles += draft_titles(p)[len(titles):]
    return {
        "script": "\n".join(" ".join(x.split()) for x in d.lines if x.strip()),
        "titles": titles,
        "summary": d.summary.strip(),
        "hashtags": normalize_tags(d.hashtags, p),
    }

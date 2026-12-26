"""upload_info.txt / script.txt 생성. 대가성 문구는 여기서 강제로 넣는다."""
from __future__ import annotations

from .script import format_price, split_lines

DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def with_disclosure(body: str) -> str:
    """본문에 문구가 이미 있든 없든, 항상 맨 위에 정확히 한 번 넣는다."""
    return f"{DISCLOSURE}\n\n{body.replace(DISCLOSURE, '').strip()}"


def build_info(p: dict) -> dict:
    benefits = "\n".join(f"✔ {b}" for b in split_lines(p["benefits"]))
    parts = [p["name"].strip()]
    if p["summary"].strip():
        parts.append(p["summary"].strip())
    parts.append(benefits)
    if p["target"].strip():
        parts.append(f"추천 대상/상황: {p['target'].strip()}")
    if p["price"].strip():
        parts.append(f"가격: {format_price(p['price'])} (영상 제작 시점 기준, 변동될 수 있습니다)")
    parts.append(f"제품 정보(제휴 링크): {p['link'].strip()}")
    parts.append(" ".join(p["hashtags"]))
    comment = f"{p['name'].strip()} 제품 정보(제휴 링크)\n{p['link'].strip()}\n\n궁금한 점은 댓글로 남겨 주세요."
    return {
        "titles": p["titles"],
        "description": with_disclosure("\n\n".join(x for x in parts if x)),
        "comment": with_disclosure(comment),
        "hashtags": " ".join(p["hashtags"]),
    }


def info_text(info: dict) -> str:
    # 어떤 경로로 만들어졌든, 문구가 없으면 파일 자체를 만들지 않는다.
    for key in ("description", "comment"):
        if not info[key].startswith(DISCLOSURE):
            raise ValueError(f"대가성 문구가 누락되었습니다: {key}")
    titles = "\n".join(f"{i}. {t}" for i, t in enumerate(info["titles"], 1))
    return (
        f"===== 유튜브 제목 추천 3안 =====\n{titles}\n\n"
        f"===== 설명란 (아래 전체 복사) =====\n{info['description']}\n\n"
        f"===== 고정댓글 (아래 전체 복사) =====\n{info['comment']}\n\n"
        f"===== 해시태그 5개 =====\n{info['hashtags']}\n"
    )


def script_text(p: dict, cuts: list[str], times: list[tuple[float, float]]) -> str:
    rows = "\n".join(
        f"[컷 {i:02d}{' · 훅' if i == 1 else ''}] {a:05.2f}~{b:05.2f}초\n{c}\n"
        for i, (c, (a, b)) in enumerate(zip(cuts, times), 1)
    )
    return (
        f"상품명: {p['name']}\n훅 스타일: {p['style']} (변형 {p['variant'] + 1})\n"
        f"음성: {p['voice']} (속도 {p['rate']:+d}%)\n\n===== 최종 대본 =====\n" + "\n".join(cuts)
        + f"\n\n===== 컷별 문장 =====\n{rows}"
    )

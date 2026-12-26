"""쿠팡 파트너스 쇼츠 반자동 제작 프로그램 (업로드는 하지 않고 파일만 만든다)."""
from __future__ import annotations

import io
import os
import subprocess
import zlib
from pathlib import Path

import streamlit as st
from PIL import Image

from core import fonts, info, projects, render, script, tts

st.set_page_config(page_title="쇼츠 반자동 제작", page_icon="🎬", layout="wide")
ss = st.session_state
FORM_KEYS = [k for k in projects.DEFAULTS if k not in ("titles", "hashtags")] + ["title0", "title1", "title2", "tags"]


# ---------------------------------------------------------------- 상태
def put(p: dict) -> None:
    """작업 내용을 화면 상태에 채운다. (위젯은 단계가 바뀌면 사라지므로 원본은 ss.p에 둔다)"""
    ss.p = {k: p[k] for k in projects.DEFAULTS if k not in ("titles", "hashtags")}
    titles = [*p["titles"], "", "", ""]
    ss.p |= {f"title{i}": titles[i] for i in range(3)} | {"tags": " ".join(p["hashtags"])}
    for k in FORM_KEYS:
        ss.pop(f"w_{k}", None)


def w(key: str) -> str:
    """위젯 키. 처음 그릴 때 저장된 값으로 초기화한다."""
    ss.setdefault(f"w_{key}", ss.p[key])
    return f"w_{key}"


def keep(*keys: str) -> None:
    for k in keys:
        ss.p[k] = ss[f"w_{k}"]


def current() -> dict:
    p = {k: ss.p[k] for k in projects.DEFAULTS if k not in ("titles", "hashtags")}
    p["titles"] = [t.strip() for i in range(3) if (t := ss.p[f"title{i}"]).strip()]
    p["hashtags"] = script.normalize_tags(ss.p["tags"].replace(",", " ").split(), p)
    return p


def reset() -> None:
    put(projects.DEFAULTS)
    ss.assets, ss.folder, ss.step, ss.result = [], None, 1, None


def go(step: int) -> None:
    ss.step = step
    st.rerun()


if "p" not in ss:
    reset()
    ss.upload_no = 0

# ---------------------------------------------------------------- 사이드바
with st.sidebar:
    st.header("작업")
    if st.button("➕ 새 작업", width="stretch"):
        reset()
        st.rerun()
    if saved := projects.list_projects():
        pick = st.selectbox("기존 작업", saved, format_func=lambda d: d.name)
        if st.button("📂 불러와서 수정·다시 렌더링", width="stretch"):
            try:
                loaded, assets = projects.load(pick)
            except (OSError, ValueError, KeyError) as e:
                st.error(f"작업을 불러오지 못했습니다: {e}")
            else:
                put(loaded)
                ss.assets, ss.folder, ss.step, ss.result = assets, pick, 2, None
                st.rerun()

    st.divider()
    st.header("설정")
    if render.ffmpeg_ready():
        st.success("FFmpeg 준비됨")
    else:
        st.error("FFmpeg 없음 (오른쪽 안내 참고)")
    ss.setdefault("font", fonts.find_font())
    font = st.text_input("자막 폰트 파일 경로", key="font", help="비어 있으면 .ttf/.otf 경로를 붙여넣으세요.").strip().strip('"')
    font_error = fonts.check_font(font)
    if font_error:
        st.error(font_error)
    else:
        st.caption("✅ 한글 표시 가능")
    api_key = st.text_input("Claude API 키 (선택)", type="password", key="api_key",
                            help="파일에 저장하지 않습니다. 환경변수 ANTHROPIC_API_KEY가 있으면 비워 두세요."
                            ).strip() or os.environ.get("ANTHROPIC_API_KEY", "")

st.title("🎬 쿠팡 파트너스 쇼츠 반자동 제작")
st.caption("자동 업로드 기능은 없습니다. 만들어진 파일을 직접 검수한 뒤 업로드하세요.")
if not render.ffmpeg_ready():
    st.warning(render.INSTALL_GUIDE)
st.markdown(" → ".join(f"**:red[{t}]**" if i == ss.step else t for i, t in
                       enumerate(["① 상품 입력", "② 대본 확인·수정", "③ 결과"], 1)))
if ss.folder:
    st.info(f"기존 작업 수정 중: `{ss.folder.name}` (다시 만들면 이 폴더의 결과를 덮어씁니다)")


# ---------------------------------------------------------------- ① 입력
def readable(name: str, data: bytes) -> bool:
    if name.lower().endswith(".mp4"):
        return True
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
        return True
    except Exception:  # 손상된 파일은 PIL이 다양한 예외를 낸다
        return False


def step_input() -> None:
    left, right = st.columns(2)
    with left:
        st.text_input("상품명 *", key=w("name"))
        st.text_input("가격", key=w("price"), placeholder="29900 또는 3만원대")
        st.text_area("핵심 장점 * (한 줄에 하나, 3~5개)", key=w("benefits"), height=140,
                     placeholder="3단계 높이 조절\n접으면 두께 3cm\n무게 1.2kg")
        st.text_input("추천 대상/상황", key=w("target"), placeholder="좁은 책상을 쓰는 자취생")
        st.text_input("쿠팡 파트너스 제휴 링크 *", key=w("link"), placeholder="https://link.coupang.com/a/...")
    with right:
        st.radio("훅 스타일", script.STYLES, key=w("style"), horizontal=True)
        st.radio("색상 변형", [0, 1, 2], key=w("variant"), horizontal=True, format_func=lambda i: f"변형 {i + 1}",
                 help="같은 스타일이라도 포인트 색과 화면 움직임이 달라집니다.")
        files = st.file_uploader("상품 이미지(jpg/png/webp) 또는 짧은 클립(mp4) *", accept_multiple_files=True,
                                 type=["jpg", "jpeg", "png", "webp", "mp4"], key=f"up_{ss.upload_no}")
        if files:
            ss.bad_files = [f.name for f in files if not readable(f.name, f.getvalue())]
            ss.assets += [{"name": f.name, "data": f.getvalue()} for f in files if f.name not in ss.bad_files]
            ss.upload_no += 1  # 업로더를 비우고 아래 목록에서 순서를 관리한다
            keep("name", "price", "benefits", "target", "link", "style", "variant")
            st.rerun()
    keep("name", "price", "benefits", "target", "link", "style", "variant")

    if ss.get("bad_files"):
        st.error("열 수 없는 이미지라 제외했습니다: " + ", ".join(ss.bad_files))
    if ss.assets:
        st.markdown("**화면 순서** (◀ ▶ 로 변경)")
        cols = st.columns(6)
        for i, a in enumerate(ss.assets):
            with cols[i % 6]:
                if a["name"].lower().endswith(".mp4"):
                    st.video(a["data"])
                else:
                    st.image(a["data"], width="stretch")
                st.caption(f"{i + 1}. {a['name']}")
                b1, b2, b3 = st.columns(3)
                if b1.button("◀", key=f"l{i}", disabled=i == 0):
                    ss.assets[i - 1], ss.assets[i] = a, ss.assets[i - 1]
                    st.rerun()
                if b2.button("▶", key=f"r{i}", disabled=i == len(ss.assets) - 1):
                    ss.assets[i + 1], ss.assets[i] = a, ss.assets[i + 1]
                    st.rerun()
                if b3.button("✕", key=f"x{i}"):
                    ss.assets.pop(i)
                    st.rerun()

    p = current()
    n = len(script.split_lines(p["benefits"]))
    missing = [label for ok, label in [(p["name"].strip(), "상품명"), (n, "핵심 장점"), (p["link"].strip(), "제휴 링크"),
                                       (ss.assets, "이미지 또는 클립")] if not ok]
    if missing:
        st.info("필수 입력: " + ", ".join(missing))
    if n and not 3 <= n <= 5:
        st.warning(f"핵심 장점은 3~5개를 권장합니다. (현재 {n}개, 기본 초안에는 최대 5개까지 사용)")
    if p["link"].strip() and "coupang.com" not in p["link"]:
        st.warning("쿠팡 링크가 아닌 것 같습니다. 제휴 링크가 맞는지 확인하세요.")

    c1, c2, c3 = st.columns(3)
    if c1.button("📝 기본 초안으로 시작", disabled=bool(missing), type="primary", width="stretch"):
        ss.p["script"] = script.draft_script(p)
        fill_meta(p, script.draft_titles(p), "", [])
        go(2)
    if c2.button("✨ Claude로 대본 생성", disabled=bool(missing) or not api_key, width="stretch",
                 help=None if api_key else "왼쪽 설정에 API 키를 넣으면 사용할 수 있습니다."):
        try:
            with st.spinner("대본 작성 중..."):
                d = script.generate_with_claude(p, api_key)
        except script.ScriptAPIError as e:
            st.error(str(e))
        else:
            ss.p["script"] = d["script"]
            fill_meta(p, d["titles"], d["summary"], d["hashtags"])
            go(2)
    if c3.button("✍️ 대본 직접 입력 / 이어서 수정", disabled=bool(missing), width="stretch"):
        if not any(ss.p[f"title{i}"] for i in range(3)):
            fill_meta(p, script.draft_titles(p), "", [])
        go(2)


def fill_meta(p: dict, titles: list[str], summary: str, tags: list[str]) -> None:
    ss.p |= {f"title{i}": t for i, t in enumerate(titles)}
    ss.p |= {"summary": summary, "tags": " ".join(script.normalize_tags(tags, p))}
    for k in ("script", "summary", "tags", "title0", "title1", "title2"):
        ss.pop(f"w_{k}", None)


# ---------------------------------------------------------------- ② 대본 확인
def step_review() -> None:
    keys = ("script", "title0", "title1", "title2", "summary", "tags", "voice", "rate", "badge", "badge_pos")
    left, right = st.columns([3, 2])
    with left:
        st.text_area("대본 (한 줄 = 한 컷, 첫 줄 = 훅)", key=w("script"), height=320,
                     placeholder="여기에 대본을 붙여넣거나 직접 쓰세요.")
        for i in range(3):
            st.text_input(f"제목 {i + 1}안", key=w(f"title{i}"), max_chars=100)
        st.text_area("설명란 핵심 요약 (선택)", key=w("summary"), height=80)
        st.text_input("해시태그 (5개로 자동 맞춤)", key=w("tags"))
    with right:
        voices = list(tts.VOICES.values())
        st.selectbox("음성", voices, key=w("voice"), format_func=lambda v: next(k for k, x in tts.VOICES.items() if x == v))
        st.slider("음성 속도 (%)", -20, 40, key=w("rate"), step=5)
        st.text_input("영상 내 대가성 안내 문구", key=w("badge"), max_chars=40,
                      help="영상 내내 표시되며 비울 수 없습니다. 예: 제휴 링크 포함 · 구매 시 수수료를 받습니다")
        st.radio("안내 위치", ["상단", "하단"], key=w("badge_pos"), horizontal=True)
    keep(*keys)
    p = current()
    cuts = script.split_cuts(p["script"])

    with right:
        sec = script.estimate_seconds(cuts, p["rate"])
        st.metric("예상 길이", f"{sec:.0f}초", help="실제 길이는 음성을 만든 뒤 확정되고, 25~45초를 벗어나면 알려드립니다.")
        if cuts and not script.MIN_SEC <= sec <= script.MAX_SEC:
            st.warning("25~45초 범위를 벗어날 것 같습니다. 문장이나 속도를 조절하세요.")
        st.markdown("**컷 미리보기**")
        for i, c in enumerate(cuts, 1):
            st.markdown(f"{'🎯 훅' if i == 1 else f'컷 {i}'} · {c.replace('*', '').replace('~', '∼')}")

    everything = "\n".join([*cuts, *p["titles"], p["summary"], " ".join(p["hashtags"]), p["benefits"], p["target"]])
    issues = script.check_text(everything)
    if issues:
        st.warning("**수정을 권장하는 표현이 있습니다**\n\n" + "\n".join(f"- `{t}`: {why}" for t, why in issues))

    # 내용이 바뀌면 키가 바뀌어 체크가 풀린다 → 항상 최종 내용을 확인하게 된다.
    stamp = zlib.crc32(repr(p).encode())
    ok = st.checkbox("훅과 모든 문장을 읽었고, 사실과 다른 내용이 없음을 확인했습니다."
                     + (" (위 경고 표현도 확인함)" if issues else ""), key=f"ok_{stamp}")
    b1, b2 = st.columns([1, 3])
    if b1.button("← 입력으로", width="stretch"):
        go(1)
    problems = [m for bad, m in [(not cuts, "대본"), (not p["titles"], "제목"), (not p["badge"].strip(), "안내 문구"),
                                 (font_error, "폰트"), (not render.ffmpeg_ready(), "FFmpeg"), (not ss.assets, "이미지"),
                                 (not p["name"].strip() or not p["link"].strip(), "상품명/링크")] if bad]
    if problems:
        st.info("확인 필요: " + ", ".join(problems))
    if b2.button("🎬 영상 만들기", type="primary", disabled=not ok or bool(problems), width="stretch"):
        make(p, cuts)


def make(p: dict, cuts: list[str]) -> None:
    bar = st.progress(0.0, "준비 중")
    try:
        ss.folder = ss.folder or projects.new_folder(p["name"])
        paths = projects.save(ss.folder, p, ss.assets)
        _, times = render.render(ss.folder, paths, cuts, p, font, lambda f, m: bar.progress(f, m))
        text = info.info_text(info.build_info(p))
        (ss.folder / "upload_info.txt").write_text(text, encoding="utf-8-sig")  # 메모장 한글 호환
        (ss.folder / "script.txt").write_text(info.script_text(p, cuts, times), encoding="utf-8-sig")
    except (render.RenderError, tts.TTSError) as e:
        bar.empty()
        st.error(str(e))
    except OSError as e:
        bar.empty()
        st.error(f"파일을 저장하지 못했습니다. 디스크 공간과 폴더 권한을 확인하세요.\n\n{e}")
    else:
        ss.result = {"info": info.build_info(p), "seconds": times[-1][1]}
        go(3)


# ---------------------------------------------------------------- ③ 결과
def step_result() -> None:
    folder: Path = ss.folder
    left, right = st.columns([2, 3])
    with left:
        st.success(f"완성! ({ss.result['seconds']:.1f}초)")
        st.video((folder / "shorts.mp4").read_bytes())
        st.code(str(folder), language=None)
        if os.name == "nt" and st.button("📁 결과 폴더 열기", width="stretch"):
            subprocess.Popen(["explorer", str(folder)])
        if st.button("← 대본 고쳐서 다시 만들기", width="stretch"):
            go(2)
    with right:
        d = ss.result["info"]
        st.markdown("**제목 3안** (오른쪽 위 아이콘으로 복사)")
        for t in d["titles"]:
            st.code(t, language=None, wrap_lines=True)
        for label, key in [("설명란", "description"), ("고정댓글", "comment"), ("해시태그", "hashtags")]:
            st.markdown(f"**{label}**")
            st.code(d[key], language=None, wrap_lines=True)
        st.info("**업로드 전 직접 확인**\n"
                "- 영상 전체를 소리와 함께 한 번 재생하기\n"
                "- 가격·옵션이 현재 상품 페이지와 같은지 확인\n"
                "- 이미지·클립의 사용 권한 확인 (상세페이지·타인 리뷰 사진은 저작권 문제가 생길 수 있음)\n"
                "- 유튜브 업로드 화면에서 **유료 프로모션 포함** 해당 여부 확인\n"
                "- 쇼츠 설명란·댓글의 링크는 클릭되지 않을 수 있으니 채널 프로필 링크도 활용")


{1: step_input, 2: step_review, 3: step_result}[ss.step]()

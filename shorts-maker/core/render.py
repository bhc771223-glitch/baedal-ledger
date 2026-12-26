"""FFmpeg(subprocess)로 shorts.mp4를 합성한다."""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import tts
from .captions import H, PRESETS, W, badge, caption, chunk, clean
from .script import MAX_SEC, MIN_SEC

FPS = 30
SS = 3  # Ken Burns 떨림을 줄이기 위한 슈퍼샘플 배율
LEAD, TAIL = 0.10, 0.30  # 컷 앞뒤 여백(초)
VIDEO_EXT = {".mp4"}
BT709 = "scale=out_color_matrix=bt709:out_range=tv"

INSTALL_GUIDE = """**FFmpeg가 설치되어 있지 않습니다.** 영상을 만들려면 한 번만 설치하면 됩니다.

**방법 1 (권장)**: `시작` → `PowerShell`을 열고 아래를 실행
```
winget install --id Gyan.FFmpeg -e
```
**방법 2 (직접 설치)**: https://www.gyan.dev/ffmpeg/builds/ 에서 `ffmpeg-release-essentials.zip`을 받아 압축을 풀고,
`bin` 폴더 안의 `ffmpeg.exe`와 `ffprobe.exe`를 이 프로그램 폴더의 `ffmpeg` 폴더에 넣기

설치 후 **이 프로그램 창(검은 창)을 닫고 다시 실행**하세요."""


class RenderError(RuntimeError):
    """화면에 그대로 보여줄 수 있는 한국어 오류."""


def find_tool(name: str) -> str:
    root = Path(__file__).resolve().parent.parent
    exe = f"{name}.exe" if os.name == "nt" else name
    for c in (root / "ffmpeg" / exe, root / "ffmpeg" / "bin" / exe):
        if c.is_file():
            return str(c)
    if found := shutil.which(name):
        return found
    # winget으로 방금 설치해 PATH가 아직 갱신되지 않은 경우
    if local := os.environ.get("LOCALAPPDATA"):
        base = Path(local) / "Microsoft" / "WinGet"
        hits = glob.glob(str(base / "Links" / exe)) + glob.glob(
            str(base / "Packages" / "Gyan.FFmpeg*" / "**" / exe), recursive=True)
        if hits:
            return hits[0]
    return ""


def ffmpeg_ready() -> bool:
    return bool(find_tool("ffmpeg") and find_tool("ffprobe"))


def _run(tool: str, args: list[str], cwd: Path) -> str:
    exe = find_tool(tool)
    if not exe:
        raise RenderError(INSTALL_GUIDE)
    head = ["-hide_banner", "-nostdin", "-y", "-loglevel", "error"] if tool == "ffmpeg" else ["-v", "error"]
    r = subprocess.run([exe, *head, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RenderError(f"{tool} 실행 오류:\n\n{r.stderr.strip()[-1500:]}")
    return r.stdout


def probe(path: Path) -> dict:
    return json.loads(_run("ffprobe", ["-show_format", "-show_streams", "-of", "json", str(path)], path.parent))


def duration(path: Path) -> float:
    return float(probe(path)["format"]["duration"])


# ------------------------------------------------------------------ 길이 계획
def fit(speech: list[float]) -> tuple[float, float]:
    """(음성 배속, 컷당 추가 여백). 25~45초에 맞출 수 없으면 오류."""
    n = len(speech)
    pads = n * (LEAD + TAIL)
    total = sum(speech) + pads
    if total > MAX_SEC - 0.5:
        room = MAX_SEC - 0.5 - pads
        tempo = sum(speech) / room if room > 0 else 99
        if tempo > 1.2:
            raise RenderError(f"대본이 너무 깁니다(약 {total:.0f}초). 45초 이내가 되도록 문장을 줄이거나 음성 속도를 올리세요.")
        return tempo, 0.0
    if total < MIN_SEC + 0.5:
        extra = (MIN_SEC + 0.5 - total) / n
        if extra > 0.8:
            raise RenderError(f"대본이 너무 짧습니다(약 {total:.0f}초). 25초 이상이 되도록 문장을 추가하거나 음성 속도를 낮추세요.")
        return 1.0, extra
    return 1.0, 0.0


def plan_shots(cut_frames: list[int], n_assets: int) -> list[int]:
    """컷마다 화면을 몇 번 바꿀지 정한다. 약 3초에 한 번, 올린 이미지는 가능한 한 모두 쓴다."""
    k = [max(1, round(f / FPS / 3)) for f in cut_frames]
    while sum(k) < n_assets:
        i = max(range(len(k)), key=lambda j: cut_frames[j] / k[j])
        if cut_frames[i] / (k[i] + 1) < FPS:  # 1초보다 짧아지면 중단
            break
        k[i] += 1
    return k


# ------------------------------------------------------------------ 화면 조각
def _canvas(src: Path, tint: str, out: Path) -> None:
    """이미지를 9:16 고해상도 캔버스로 만든다. 세로 사진은 꽉 채우고, 나머지는 흐린 배경 위에 올린다."""
    try:
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im).convert("RGBA")
    except (OSError, Image.DecompressionBombError) as e:
        raise RenderError(f"이미지를 열 수 없습니다: {src.name}") from e
    flat = Image.new("RGB", im.size, "white")
    flat.paste(im, mask=im.getchannel("A"))
    cw, ch = W * 2, H * 2
    if flat.width / flat.height <= 0.62:
        ImageOps.fit(flat, (cw, ch), Image.LANCZOS).save(out)
        return
    bg = ImageOps.fit(flat, (W // 4, H // 4)).filter(ImageFilter.GaussianBlur(18))
    bg = Image.blend(bg, Image.new("RGB", bg.size, tint), 0.55).resize((cw, ch), Image.BICUBIC)
    # 확대해도 상품이 잘리지 않고, 상·하단 자막과도 겹치지 않는 크기
    fg = ImageOps.contain(flat, (int(cw * 0.84), int(ch * 0.43)), Image.LANCZOS)
    mask = Image.new("L", fg.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, fg.width - 1, fg.height - 1), 48, fill=255)
    bg.paste(fg, ((cw - fg.width) // 2, int(ch * 0.42) - fg.height // 2), mask)
    bg.save(out)


_ENC = ["-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p", "-r", str(FPS)]


def _image_shot(png: str, frames: int, idx: int, zoom: float, out: str, work: Path) -> None:
    t = f"(on/{max(1, frames - 1)})"
    ease = f"(0.5-0.5*cos(PI*{t}))"
    z = f"1+{zoom}*{ease}" if idx % 2 == 0 else f"1+{zoom}*(1-{ease})"  # 줌인 ↔ 줌아웃 교대
    fx, fy = [(0.5, 0.5), (0.35, 0.45), (0.65, 0.45), (0.5, 0.35)][idx % 4]
    vf = (f"scale={W * SS}:{H * SS}:flags=bicubic:out_color_matrix=bt709:out_range=tv,format=yuv444p,"
          f"zoompan=z='{z}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d={frames}:s={W}x{H}:fps={FPS},setsar=1")
    _run("ffmpeg", ["-i", png, "-vf", vf, "-frames:v", str(frames), *_ENC, out], work)


def _clip_shot(src: Path, start: float, frames: int, out: str, work: Path) -> None:
    fc = (f"[0:v]fps={FPS},split[a][b];"
          f"[a]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,crop={W // 4}:{H // 4},gblur=12,"
          f"eq=brightness=-0.12,scale={W}:{H}[bg];"
          f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,{BT709},format=yuv420p,setsar=1[v]")
    _run("ffmpeg", ["-stream_loop", "-1", "-ss", f"{start:.3f}", "-i", str(src), "-filter_complex", fc, "-map", "[v]",
                    "-frames:v", str(frames), *_ENC, out], work)


# ------------------------------------------------------------------ 전체 합성
def render(folder: Path, assets: list[Path], cuts: list[str], p: dict, font: str,
           progress: Callable[[float, str], None] = lambda f, m: None) -> tuple[Path, list[tuple[float, float]]]:
    if not ffmpeg_ready():
        raise RenderError(INSTALL_GUIDE)
    if not assets or not cuts:
        raise RenderError("이미지(또는 클립)와 대본이 필요합니다.")
    if not p["badge"].strip():
        raise RenderError("영상 내 대가성 안내 문구는 비울 수 없습니다.")
    preset, work = PRESETS[p["style"]], folder / "_work"
    work.mkdir(exist_ok=True)

    # 1) 음성: 앞뒤 무음을 잘라 길이를 정확히 잰다
    trim = "silenceremove=start_periods=1:start_threshold=-50dB"
    speech = []
    for i, c in enumerate(cuts):
        progress(0.25 * i / len(cuts), f"음성 생성 {i + 1}/{len(cuts)}")
        mp3 = tts.synthesize(clean(c), p["voice"], p["rate"], work)
        _run("ffmpeg", ["-i", mp3.name, "-af", f"{trim},areverse,{trim},areverse", "-ar", "48000", "-ac", "1",
                        f"raw_{i:02d}.wav"], work)
        speech.append(duration(work / f"raw_{i:02d}.wav"))
    tempo, extra = fit(speech)

    frames, times, t = [], [], 0.0
    for i, s in enumerate(speech):
        n = round((LEAD + s / tempo + TAIL + extra) * FPS)
        _run("ffmpeg", ["-i", f"raw_{i:02d}.wav", "-af",
                        f"atempo={tempo:.4f},adelay={int(LEAD * 1000)},apad,atrim=end_sample={n * 48000 // FPS}",
                        "-ar", "48000", f"cut_{i:02d}.wav"], work)
        frames.append(n)
        times.append((t, t + n / FPS))
        t += n / FPS
    total = t

    # 2) 화면 조각
    is_video = [a.suffix.lower() in VIDEO_EXT for a in assets]
    clip_len = [duration(a) if v else 0.0 for a, v in zip(assets, is_video)]
    clip_pos = [0.0] * len(assets)
    for j, a in enumerate(assets):
        if not is_video[j]:
            _canvas(a, preset.tint, work / f"img_{j:02d}.png")
    shots = [n // k + (1 if r < n % k else 0) for n, k in zip(frames, plan_shots(frames, len(assets))) for r in range(k)]
    names = []
    for s, n in enumerate(shots):
        progress(0.30 + 0.45 * s / len(shots), f"화면 효과 {s + 1}/{len(shots)}")
        j, name = s % len(assets), f"shot_{s:03d}.mp4"
        if is_video[j]:
            if clip_pos[j] + n / FPS > clip_len[j]:
                clip_pos[j] = 0.0
            _clip_shot(assets[j], clip_pos[j], n, name, work)
            clip_pos[j] += n / FPS
        else:
            # 이미지 한 장을 반복해도 매번 다른 움직임이 되도록 순번을 섞는다
            _image_shot(f"img_{j:02d}.png", n, s + s // len(assets) + p["variant"], preset.zoom, name, work)
        names.append(name)
    (work / "video.txt").write_text("".join(f"file '{n}'\n" for n in names), encoding="utf-8")
    (work / "audio.txt").write_text("".join(f"file 'cut_{i:02d}.wav'\n" for i in range(len(cuts))), encoding="utf-8")

    # 3) 자막
    layers: list[tuple[str, int, int, float, float]] = []
    for i, (c, (a, b)) in enumerate(zip(cuts, times)):
        parts = chunk(c, 34 if i == 0 else 26)
        chars, pos = sum(map(len, parts)), a
        for k, part in enumerate(parts):
            end = b if k == len(parts) - 1 else pos + (b - a) * len(part) / chars
            name = f"cap_{i:02d}_{k}.png"
            x, y = caption(part, font, preset, p["variant"], i == 0, p["badge_pos"], work / name)
            layers.append((name, x, y, pos, end))
            pos = end

    x, y = badge(p["badge"].strip(), font, p["badge_pos"], work / "badge.png")
    layers.append(("badge.png", x, y, 0.0, total + 1))  # 항상 맨 위 레이어

    # 4) 최종 합성
    progress(0.78, "자막·음성 합성 중")
    args = ["-f", "concat", "-safe", "0", "-i", "video.txt", "-f", "concat", "-safe", "0", "-i", "audio.txt"]
    fc, last = [], "0:v"
    for i, (name, x, y, a, b) in enumerate(layers):
        args += ["-i", name]
        fc.append(f"[{i + 2}:v]{BT709},format=yuva420p[p{i}]")
        fc.append(f"[{last}][p{i}]overlay={x}:{y}:enable='gte(t,{a:.3f})*lt(t,{b - 0.001:.3f})'[v{i}]")
        last = f"v{i}"
    fc.append(f"[{last}]format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709[v]")
    fc.append("[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    _run("ffmpeg", [*args, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
                    "-frames:v", str(sum(frames)), "-t", f"{total:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-profile:v", "high", "-pix_fmt", "yuv420p",
                    "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart", "final.mp4"], work)

    # 5) 규격 확인 후 결과 폴더로 이동
    progress(0.97, "결과 확인 중")
    v = next(s for s in probe(work / "final.mp4")["streams"] if s["codec_type"] == "video")
    sec = duration(work / "final.mp4")
    if (v["width"], v["height"], v["codec_name"], v["r_frame_rate"]) != (W, H, "h264", f"{FPS}/1") \
            or not MIN_SEC <= sec <= MAX_SEC + 0.1:
        raise RenderError(f"결과 영상 규격이 맞지 않습니다: {v['width']}x{v['height']} {v['codec_name']} {sec:.1f}초")
    out = folder / "shorts.mp4"
    try:
        (work / "final.mp4").replace(out)
    except PermissionError as e:
        raise RenderError("shorts.mp4가 다른 프로그램에서 열려 있습니다. 재생기를 닫고 다시 시도하세요.") from e
    for f in work.iterdir():  # 음성 캐시만 남기고 정리
        if f.suffix != ".mp3":
            f.unlink(missing_ok=True)
    progress(1.0, "완료")
    return out, times

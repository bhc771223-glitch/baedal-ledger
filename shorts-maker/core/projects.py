"""output/YYYYMMDD_상품명/ 폴더와 project.json 저장·불러오기."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path

from .script import STYLES

OUTPUT = Path(__file__).resolve().parent.parent / "output"

DEFAULTS: dict = {
    "name": "", "price": "", "benefits": "", "target": "", "link": "",
    "style": STYLES[0], "variant": 0, "script": "", "titles": ["", "", ""], "summary": "",
    "hashtags": [], "voice": "ko-KR-SunHiNeural", "rate": 10,
    "badge": "제휴 링크 포함", "badge_pos": "상단",
}


def safe_name(name: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    return re.sub(r"\s+", "_", s.strip())[:40].strip("._ ") or "상품"


def new_folder(name: str) -> Path:
    base = OUTPUT / f"{date.today():%Y%m%d}_{safe_name(name)}"
    path, n = base, 2
    while path.exists():
        path, n = base.with_name(f"{base.name}_{n}"), n + 1
    path.mkdir(parents=True)
    return path


def save(folder: Path, p: dict, assets: list[dict]) -> list[Path]:
    """입력값과 원본 이미지/클립을 저장한다. assets: [{'name', 'data'}] (순서대로)"""
    adir = folder / "assets"
    adir.mkdir(exist_ok=True)
    paths, meta = [], []
    for a in assets:
        fname = hashlib.sha256(a["data"]).hexdigest()[:16] + Path(a["name"]).suffix.lower()
        if not (adir / fname).exists():
            (adir / fname).write_bytes(a["data"])
        paths.append(adir / fname)
        meta.append({"name": a["name"], "file": fname})
    for old in adir.iterdir():
        if old not in paths:
            old.unlink()
    data = {k: p[k] for k in DEFAULTS} | {"assets": meta}
    (folder / "project.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths


def list_projects() -> list[Path]:
    if not OUTPUT.exists():
        return []
    return sorted((f.parent for f in OUTPUT.glob("*/project.json")), key=lambda d: d.name, reverse=True)


def load(folder: Path) -> tuple[dict, list[dict]]:
    data = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    p = {k: data.get(k, v) for k, v in DEFAULTS.items()}
    assets = [
        {"name": m["name"], "data": f.read_bytes()}
        for m in data.get("assets", []) if (f := folder / "assets" / Path(m["file"]).name).exists()
    ]
    return p, assets

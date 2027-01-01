"""Read config.yaml and work out per-class settings (colour, thresholds, min area)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PROJECT_DIR / "config.yaml"
LOCAL_PATH_FILE = PROJECT_DIR / "local_path.txt"   # optional: one line with a folder path

# Colours for classes that are not listed in config.yaml (tab20-like palette)
AUTO_COLOURS = [
    "#e6194b", "#f58231", "#ffe119", "#911eb4", "#46f0f0", "#f032e6",
    "#bcf60c", "#fabebe", "#008080", "#e6beff", "#9a6324", "#fffac8",
    "#800000", "#aaffc3", "#808000", "#ffd8b1", "#000075", "#a9a9a9",
]


@dataclass
class ClassInfo:
    id: int
    name: str
    color: str
    ai_prompts: list[str]     # one or more phrases searched separately by the AI
    box_threshold: float
    text_threshold: float
    min_area_px: int
    min_area_m2: float | None
    color_check: str | None = None   # e.g. "water": AI outlines must contain water colours
    color_check_min: float = 0.25    # ... at least this share of their pixels
    add_color_rule: bool = False     # AI method: also add pixels found by the colour rule
    morph_kernel: int | None = None  # per-class smoothing brush (None = use cleanup default)

    @property
    def rgb(self) -> tuple[int, int, int]:
        h = self.color.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def load_config(path: str | os.PathLike | None = None) -> dict:
    path = Path(path) if path else DEFAULT_CONFIG
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg.setdefault("ai", {})
    cfg.setdefault("tiling", {})
    cfg.setdefault("cleanup", {})
    cfg.setdefault("classes", {})
    cfg.setdefault("classic", {})
    return cfg


def install_dir() -> Path:
    """Folder that holds "venv" and "models": the one written in local_path.txt,
    or the project folder if that file doesn't exist. (_paths.bat does the same.)"""
    if LOCAL_PATH_FILE.is_file():
        for line in LOCAL_PATH_FILE.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.replace('"', "").strip()
            if line:
                return Path(line)
    return PROJECT_DIR


def model_dir(cfg: dict) -> Path:
    """Folder for the AI model files: model_cache_dir in config.yaml, or <install folder>/models."""
    override = str(cfg.get("model_cache_dir") or "").strip()
    return Path(override) if override else install_dir() / "models"


def apply_overrides(cfg: dict, items: list[str]) -> list[str]:
    """Apply 'a.b.c=value' settings (for one run only) on top of config.yaml.
    The value is read like YAML, so 400 -> number, true -> yes/no, [a, b] -> list."""
    done = []
    for item in items:
        if "=" not in item:
            raise ValueError(f"--set needs KEY=VALUE, got: {item!r}")
        key, raw = item.split("=", 1)
        parts = [k.strip() for k in key.split(".") if k.strip()]
        value = yaml.safe_load(raw.strip()) if raw.strip() else None
        node = cfg
        for k in parts[:-1]:
            if not isinstance(node.get(k), dict):
                node[k] = {}
            node = node[k]
        node[parts[-1]] = value
        done.append(f"{'.'.join(parts)} = {value!r}")
    return done


def parse_prompt(prompt: str) -> list[str]:
    """'road, waterbody,  forest' -> ['road', 'waterbody', 'forest'] (keeps order, removes duplicates)."""
    names = []
    for part in prompt.replace(";", ",").split(","):
        name = " ".join(part.strip().lower().split())
        if name and name not in names:
            names.append(name)
    if not names:
        raise ValueError("The prompt is empty. Example: --prompt \"road, waterbody, forest\"")
    return names


def _as_list(v) -> list[str]:
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [str(v).strip()]


def build_classes(names: list[str], cfg: dict) -> list[ClassInfo]:
    ai = cfg["ai"]
    cleanup = cfg["cleanup"]
    known = {k.lower(): (v or {}) for k, v in cfg["classes"].items()}
    out, auto_i = [], 0
    for i, name in enumerate(names, start=1):
        c = known.get(name, {})
        color = c.get("color")
        if not color:
            color = AUTO_COLOURS[auto_i % len(AUTO_COLOURS)]
            auto_i += 1
        out.append(ClassInfo(
            id=i,
            name=name,
            color=str(color),
            ai_prompts=_as_list(c.get("ai_prompt") or name),
            box_threshold=float(c.get("box_threshold", ai.get("default_box_threshold", 0.24))),
            text_threshold=float(c.get("text_threshold", ai.get("default_text_threshold", 0.24))),
            min_area_px=int(c.get("min_area_px", cleanup.get("default_min_area_px", 40))),
            min_area_m2=(float(c["min_area_m2"]) if c.get("min_area_m2") is not None else None),
            color_check=(str(c["color_check"]).strip() or None) if c.get("color_check") else None,
            color_check_min=float(c.get("color_check_min", 0.25)),
            add_color_rule=bool(c.get("add_color_rule", False)),
            morph_kernel=(int(c["morph_kernel"]) if c.get("morph_kernel") is not None else None),
        ))
    return out

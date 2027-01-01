"""Natural-language interface: turn a plain-English request into a classification PLAN.

Two ways to understand the sentence:
  1. Built-in rules (default, offline, free): word lists + patterns.
  2. Claude (optional): if the 'anthropic' library is installed and an API key is set,
     Claude reads the sentence and fills in the same plan (handles unusual wording).
Both produce the same Plan object, which ask.py then runs with classify.py.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .settings import PROJECT_DIR, parse_prompt


def parse_prompt_default(cfg: dict) -> list[str]:
    """Classes used when the sentence names none (default_prompt in config.yaml)."""
    return parse_prompt(cfg.get("default_prompt", "road, waterbody, forest"))

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")
KNOWN_CLASSES = ["road", "waterbody", "forest", "building", "grass", "bare soil"]

# words people use -> class name used by the tool (checked as whole words)
SYNONYMS: dict[str, list[str]] = {
    "road": ["roads?", "streets?", "highways?", "motorways?", "asphalt", "avenues?", "lanes?",
             "road network", "paved roads?", "freeways?"],
    "waterbody": ["water ?bod(?:y|ies)", "water", "lakes?", "rivers?", "seas?", "ponds?",
                  "harbou?rs?", "ports?", "reservoirs?", "canals?", "(?:swimming )?pools?", "ocean", "coast"],
    "forest": ["forests?", "trees?", "woods?", "woodlands?", "vegetation", "greenery", "canopy",
               "jungle", "tree cover", "green areas?"],
    "building": ["buildings?", "houses?", "roofs?", "rooftops?", "structures?", "homes?", "built[- ]up"],
    "grass": ["grass(?:land)?", "lawns?", "meadows?", "fields?", "turf"],
    "bare soil": ["bare soil", "soil", "sand", "dirt", "bare ground", "barren(?: land)?"],
}

NEGATORS = r"(?:without|exclud(?:e|ing)|ignor(?:e|ing)|skip(?:ping)?|remov(?:e|ing)|except|not|no|don'?t (?:count|include|want|show))"


@dataclass
class Plan:
    action: str = "classify"            # classify | help | list | quit
    image: str | None = None            # full path of the image
    image_hint: str | None = None       # what the user said about the image
    classes: list[str] = field(default_factory=list)
    method: str | None = None           # ai | classic | None (= default)
    pixel_size: float | None = None
    exclude_pools: bool = False
    min_area_value: float | None = None
    min_area_unit: str | None = None    # "m2" | "px"
    tile_size: int | None = None
    sensitivity: float = 0.0            # <0 = find more, >0 = stricter
    output_name: str | None = None
    open_qgis: bool = False
    ask_classes: list[str] = field(default_factory=list)   # "how much forest?" -> ["forest"]
    understood_by: str = "built-in rules"
    reply: str | None = None            # message for the user (help / problems)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- images

def search_folders() -> list[Path]:
    home = Path.home()
    folders = [PROJECT_DIR / "samples", home / "Desktop", home / "OneDrive" / "Desktop",
               home / "Downloads", home / "Pictures", home / "Documents", Path.cwd()]
    seen, out = set(), []
    for f in folders:
        key = str(f).lower()
        if f.is_dir() and key not in seen:
            seen.add(key)
            out.append(f)
    return out


def list_images(limit_per_folder: int = 40) -> list[Path]:
    imgs = []
    for folder in search_folders():
        try:
            files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXT]
        except OSError:
            continue
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        imgs.extend(files[:limit_per_folder])
    return imgs


def _folder_from_words(text: str) -> Path | None:
    home = Path.home()
    for word, path in (("desktop", home / "Desktop"), ("download", home / "Downloads"),
                       ("picture", home / "Pictures"), ("sample", PROJECT_DIR / "samples"),
                       ("document", home / "Documents")):
        if word in text:
            return path
    return None


def find_image(text: str, previous: str | None = None) -> tuple[str | None, str | None]:
    """Return (image path or None, the words that named it)."""
    low = text.lower()
    candidates = []
    # 1) full Windows paths, quoted names, plain file names
    candidates += re.findall(r'"([^"]+\.(?:jpe?g|png|tiff?|bmp))"', text, re.I)
    candidates += re.findall(r"'([^']+\.(?:jpe?g|png|tiff?|bmp))'", text, re.I)
    candidates += re.findall(r"([A-Za-z]:[\\/][^\"'<>|?*\n]*?\.(?:jpe?g|png|tiff?|bmp))\b", text, re.I)
    candidates += re.findall(r"([\w\-.]+\.(?:jpe?g|png|tiff?|bmp))\b", text, re.I)
    for c in candidates:
        p = Path(c.strip())
        if p.is_file():
            return str(p.resolve()), c
        hint_folder = _folder_from_words(low)
        folders = ([hint_folder] if hint_folder else []) + search_folders()
        for folder in folders:
            if folder and folder.is_dir():
                for f in folder.iterdir():
                    if f.is_file() and f.name.lower() == p.name.lower():
                        return str(f.resolve()), c
        # name without the folder part, extension typed slightly differently
        stem = p.name.split(".")[0].lower()
        for f in list_images():
            if f.name.split(".")[0].lower() == stem:
                return str(f.resolve()), c
    if candidates:
        return None, candidates[0]

    # 2) "latest / newest image on my desktop"
    if re.search(r"\b(latest|newest|last|recent|most recent)\b", low):
        folder = _folder_from_words(low)
        imgs = [p for p in list_images() if folder is None or p.parent == folder]
        imgs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        if imgs:
            return str(imgs[0].resolve()), "the newest image" + (f" in {folder.name}" if folder else "")

    # 3) a word in the sentence matches an image name ("classify satellite", "the sample image")
    words = set(re.findall(r"[a-z0-9_\-]+", low))
    for f in list_images():
        stem = f.name.split(".")[0].lower()
        if stem in words and len(stem) > 2:
            return str(f.resolve()), stem

    # 4) "same image", "it", "again" -> the previous one
    if previous:
        return previous, "the same image as before"
    return None, None


# ---------------------------------------------------------------- classes

def canonical_class(name: str) -> str:
    """'trees' -> 'forest', 'swimming pools' -> 'waterbody'; unknown names are kept as typed."""
    n = " ".join(name.lower().strip().split())
    for cls, pats in SYNONYMS.items():
        if n == cls or any(re.fullmatch(p, n) for p in pats):
            return cls
    return n


QUOTED = re.compile(r"""(?:^|[\s(,])["']([^"']{2,40})["'](?=$|[\s,.;:)!?])""")


def _find_classes(text: str) -> list[str]:
    """Classes in the order they are written: quoted names ('solar panel') + known words."""
    found = []  # (position, class)
    for m in QUOTED.finditer(text):
        if not m.group(1).lower().endswith(IMAGE_EXT):
            found.append((m.start(1), canonical_class(m.group(1))))
    rest = QUOTED.sub(lambda m: " " * len(m.group(0)), text)   # don't read words inside quotes twice
    for cls, pats in SYNONYMS.items():
        for pat in pats:
            for m in re.finditer(rf"\b{pat}\b", rest):
                found.append((m.start(), cls))
    out = []
    for _, cls in sorted(found):
        if cls not in out:
            out.append(cls)
    return out


def _explicit_classes(text: str) -> list[str] | None:
    """'classes: solar panel, parking lot' -> exactly those classes."""
    m = re.search(r"\bclass(?:es)?\s*[:=]\s*([^\n;]+)", text, re.I)
    if not m:
        return None
    part = re.split(r"\b(?:using|with|on|in|from|fast|quick|ai|method)\b", m.group(1))[0]
    names = [canonical_class(x) for x in re.split(r",|\band\b", part) if x.strip()]
    return [n for i, n in enumerate(names) if n and n not in names[:i]]


# ---------------------------------------------------------------- the rule-based parser

HELP_TEXT = """\
Tell me in plain English what to do. Examples:
  classify satellite.png on my desktop
  find roads, trees and water in sample.jpg.jpeg
  map buildings and grass in the newest image in Downloads
  find forest and water but ignore swimming pools, 0.5 m per pixel
  how much forest is in the sample image? open it in qgis
  detect "solar panel" and roads in C:\\maps\\town.tif, more sensitive
Words I understand:
  classes : road/street/highway, water/lake/river/sea/pool, trees/forest/vegetation,
            building/house/roof, grass/lawn/field, bare soil/sand  (or classes: a, b, c)
  method  : AI is always used, unless you say fast / quick / classic
            (= quick test mode with colour rules, less accurate for roads)
  size    : "0.5 m per pixel", "30 cm resolution"
  clean-up: "ignore pools", "ignore patches smaller than 100 m2" (or 50 pixels)
  AI      : "more sensitive" / "stricter", "small tiles"
  other   : "open in qgis", "save as myrun", "how much / what percentage ...", "list images"
Type 'quit' to stop."""


def parse_rules(text: str, previous_image: str | None = None,
                previous_classes: list[str] | None = None) -> Plan:
    plan = Plan()
    raw = text.strip()
    low = " ".join(raw.lower().split())

    if low in ("quit", "exit", "bye", "q", "stop"):
        plan.action = "quit"
        return plan
    if low in ("help", "?", "examples") or re.fullmatch(r"(what|how) (can|do) (you|i) .*", low):
        plan.action, plan.reply = "help", HELP_TEXT
        return plan
    if re.search(r"\b(list|show|which|what)\b.*\b(images|pictures|files)\b", low) and not re.search(
            r"\b(classify|find|detect|map)\b", low):
        plan.action = "list"
        return plan

    # image first (so words inside the file name are not read as classes)
    plan.image, plan.image_hint = find_image(raw, previous_image)
    work = low
    if plan.image_hint:
        work = work.replace(plan.image_hint.lower(), " ")
        if plan.image:
            work = work.replace(Path(plan.image).name.lower(), " ")
    work = re.sub(r"[a-z]:[\\/]\S+", " ", work)

    # "ignore (swimming) pools"  -> keep water, but remove small pools
    pool_neg = re.compile(rf"\b{NEGATORS}\s+(?:the\s+|any\s+|small\s+|tiny\s+)*(?:swimming\s+)?pools?\b")
    if pool_neg.search(work):
        plan.exclude_pools = True
        work = pool_neg.sub(" ", work)
    # "without trees", "no buildings" -> drop that class
    dropped = []
    for cls, pats in SYNONYMS.items():
        for pat in pats:
            rx = re.compile(rf"\b{NEGATORS}\s+(?:the\s+|any\s+)?{pat}\b")
            if rx.search(work):
                dropped.append(cls)
                work = rx.sub(" ", work)

    # method
    if re.search(r"\b(no|without|not?)\s+(the\s+)?ai\b", work) or re.search(
            r"\b(fast|faster|fastest|quick|quickly|quickest|classic|simple|colou?r rules?|rough)\b", work):
        plan.method = "classic"
    elif re.search(r"\b(ai|a\.i\.|accurate|accurately|best|precise|precisely|detailed|high quality|careful|langsam)\b", work):
        plan.method = "ai"

    # pixel size: "0.5 m per pixel", "50cm/pixel", "resolution of 30 cm", "pixel size 0.3"
    m = (re.search(r"(\d+(?:\.\d+)?)\s*(cm|centimet(?:er|re)s?|m|met(?:er|re)s?)\s*(?:per|/|a|each|for each)\s*(?:pixel|px)", work)
         or re.search(r"(?:pixel size|resolution|gsd|each pixel is|one pixel is|1 pixel is|pixel is)\s*(?:of|is|=|:)?\s*(\d+(?:\.\d+)?)\s*(cm|centimet\w*|m\b|met\w*)?", work))
    if m:
        val = float(m.group(1))
        unit = (m.group(2) or "m").lower()
        plan.pixel_size = val / 100 if unit.startswith("c") else val

    # minimum area: "smaller than 100 m2", "under 50 pixels"
    m = re.search(r"(?:smaller|less|tinier|under|below)\s*(?:than)?\s*(\d+(?:\.\d+)?)\s*"
                  r"(m2|m²|sq\.? ?m|square met(?:er|re)s?|sqm|pixels?|px|hectares?|ha)\b", work)
    if m:
        val, unit = float(m.group(1)), m.group(2)
        if unit.startswith(("pixel", "px")):
            plan.min_area_value, plan.min_area_unit = val, "px"
        elif unit.startswith(("hectare", "ha")):
            plan.min_area_value, plan.min_area_unit = val * 10000, "m2"
        else:
            plan.min_area_value, plan.min_area_unit = val, "m2"
        work = work.replace(m.group(0), " ")

    # tiles
    m = re.search(r"tiles?(?: size)?(?: of)?\s*(\d{3,4})", work) or re.search(r"(\d{3,4})\s*(?:px|pixel)?\s*tiles?", work)
    if m:
        plan.tile_size = int(m.group(1))
    elif re.search(r"\b(small|smaller|tiny) tiles?\b", work):
        plan.tile_size = 512
    elif re.search(r"\b(big|bigger|large|larger) tiles?\b", work):
        plan.tile_size = 1024

    # sensitivity
    if re.search(r"\b(more sensitive|find more|detect more|catch more|generous|lower threshold|don'?t miss)\b", work):
        plan.sensitivity = -0.04
    elif re.search(r"\b(less sensitive|stricter|strict|fewer mistakes|only (?:the )?sure|confident|higher threshold|less false)\b", work):
        plan.sensitivity = 0.05

    # output name
    m = re.search(r"\b(?:save|store|name|call)\s+(?:it|this|the results?|outputs?|everything)?\s*(?:as|to|into|in|under)\s+(?:a\s+)?(?:folder\s+)?[\"']?([a-z0-9][\w\-]*)", work)
    if m and m.group(1) not in ("qgis", "the", "my", "a"):
        plan.output_name = m.group(1)

    plan.open_qgis = bool(re.search(r"\b(open|show|load|display|view|put)\b[^.]*\bqgis\b|\bin qgis\b", work))

    # classes
    explicit = _explicit_classes(raw)
    if explicit:
        plan.classes = explicit
    else:
        if re.search(r"\b(everything|all classes|all land ?cover|all types|every class)\b", work):
            plan.classes = list(KNOWN_CLASSES)
        else:
            plan.classes = _find_classes(work)
    # "now water too" / "also add buildings" -> keep the classes of the previous request
    if previous_classes and re.search(r"\b(too|also|as well|add|plus|additionally)\b", work):
        plan.classes = list(dict.fromkeys(previous_classes + plan.classes))
    plan.classes = [c for c in plan.classes if c not in dropped]
    if plan.exclude_pools and not plan.classes:
        plan.classes = ["waterbody"]

    # "how much forest", "what percentage is water"
    if re.search(r"\b(how much|how many|what (?:percent(?:age)?|share|fraction|area|proportion)|percentage of|area of|coverage)\b", work):
        plan.ask_classes = list(plan.classes)
    return plan


# ---------------------------------------------------------------- Claude (optional)

CLAUDE_MODEL = "claude-opus-5-5"

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["classify", "help", "list_images"],
                   "description": "classify = run the tool; help = user asks what is possible; list_images = user wants to see available images"},
        "image": {"anyOf": [{"type": "string"}, {"type": "null"}],
                  "description": "image file the user means: a full path or a file name from the list given, or null if unclear"},
        "classes": {"type": "array", "items": {"type": "string"},
                    "description": "land-cover classes to find, in the user's order. Use road, waterbody, forest, building, grass, 'bare soil' where they fit; otherwise short English nouns"},
        "method": {"type": "string", "enum": ["ai", "classic", "default"],
                   "description": "classic = quick test with colour rules (user says fast/quick/simple); ai = accurate LangSAM; default = not mentioned (AI is used)"},
        "pixel_size_m": {"anyOf": [{"type": "number"}, {"type": "null"}],
                         "description": "ground size of one pixel in metres, if the user said it"},
        "exclude_pools": {"type": "boolean", "description": "true if the user wants swimming pools left out"},
        "min_area_value": {"anyOf": [{"type": "number"}, {"type": "null"}],
                           "description": "remove patches smaller than this (only if the user asked)"},
        "min_area_unit": {"type": "string", "enum": ["m2", "px", "none"]},
        "tile_size": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "sensitivity": {"type": "string", "enum": ["normal", "more", "less"],
                        "description": "more = find more (lower AI thresholds), less = stricter"},
        "output_name": {"anyOf": [{"type": "string"}, {"type": "null"}],
                        "description": "results folder name if the user named one (letters, digits, - or _)"},
        "open_qgis": {"type": "boolean"},
        "ask_classes": {"type": "array", "items": {"type": "string"},
                        "description": "classes whose area/percentage the user explicitly asked about"},
        "reply": {"anyOf": [{"type": "string"}, {"type": "null"}],
                  "description": "short message to the user ONLY if the request is unclear or not about land-cover classification"},
    },
    "required": ["action", "image", "classes", "method", "pixel_size_m", "exclude_pools", "min_area_value",
                 "min_area_unit", "tile_size", "sensitivity", "output_name", "open_qgis", "ask_classes", "reply"],
    "additionalProperties": False,
}

CLAUDE_SYSTEM = """You turn a user's plain-English request into settings for a land-cover \
classification tool that works on one RGB satellite/aerial image at a time. The tool can find any \
class name; it has tuned settings for: road, waterbody, forest, building, grass, bare soil. \
Map everyday words to those names (trees/woods -> forest, lake/sea/river/pool -> waterbody, \
houses/roofs -> building, lawn -> grass, sand -> bare soil). Keep other class names short \
(e.g. "solar panel"). Pick the image from the list of files you are given when the user names or \
describes it ("the newest one on my desktop"); never invent a path. Fill only what the user said; \
use "default", null, false or empty lists otherwise."""


def claude_available() -> tuple[bool, str]:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False, "the 'anthropic' library is not installed"
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return False, "no ANTHROPIC_API_KEY is set"
    return True, "ok"


def parse_claude(text: str, previous_image: str | None = None,
                 previous_classes: list[str] | None = None) -> Plan:
    """Ask Claude to fill in the plan. Raises on any API problem (caller falls back to rules)."""
    import anthropic

    images = list_images()
    listing = "\n".join(f"- {p}  (modified {__import__('time').strftime('%Y-%m-%d %H:%M', __import__('time').localtime(p.stat().st_mtime))})"
                        for p in images[:80]) or "(none found)"
    user = (f"Image files on this computer:\n{listing}\n\n"
            f"Image used in the previous request: {previous_image or 'none'}\n"
            f"Classes of the previous request: {', '.join(previous_classes or []) or 'none'}\n\n"
            f"User request:\n{text}")
    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2048,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",              # if a safety filter declines, the API retries on another model
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
        system=CLAUDE_SYSTEM,
        messages=[{"role": "user", "content": user}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Claude's answer was cut off")
    data = json.loads(next(b.text for b in response.content if b.type == "text"))
    return plan_from_dict(data, text, previous_image)


def plan_from_dict(d: dict, text: str, previous_image: str | None) -> Plan:
    """Convert Claude's JSON into a Plan, checking every value (never trust it blindly)."""
    plan = Plan(understood_by="Claude")
    plan.action = {"list_images": "list"}.get(d.get("action"), d.get("action") or "classify")
    if plan.action not in ("classify", "help", "list"):
        plan.action = "classify"
    if plan.action == "help":
        plan.reply = HELP_TEXT
        return plan
    hint = d.get("image")
    if hint:
        p = Path(hint)
        plan.image = str(p.resolve()) if p.is_file() else find_image(f'"{hint}"', None)[0]
        plan.image_hint = hint
    elif previous_image:
        plan.image, plan.image_hint = previous_image, "the same image as before"
    plan.classes = [c for c in dict.fromkeys(canonical_class(c) for c in d.get("classes") or []) if c][:12]
    plan.method = d.get("method") if d.get("method") in ("ai", "classic") else None
    ps = d.get("pixel_size_m")
    plan.pixel_size = float(ps) if isinstance(ps, (int, float)) and 0 < ps < 1000 else None
    plan.exclude_pools = bool(d.get("exclude_pools"))
    mv, mu = d.get("min_area_value"), d.get("min_area_unit")
    if isinstance(mv, (int, float)) and mv > 0 and mu in ("m2", "px"):
        plan.min_area_value, plan.min_area_unit = float(mv), mu
    ts = d.get("tile_size")
    plan.tile_size = int(ts) if isinstance(ts, int) and 128 <= ts <= 4096 else None
    plan.sensitivity = {"more": -0.04, "less": 0.05}.get(d.get("sensitivity"), 0.0)
    name = d.get("output_name")
    plan.output_name = re.sub(r"[^\w\-]", "_", name)[:60] if name else None
    plan.open_qgis = bool(d.get("open_qgis"))
    plan.ask_classes = [canonical_class(c) for c in d.get("ask_classes") or []]
    plan.reply = d.get("reply")
    return plan


def understand(text: str, previous_image: str | None = None, use_claude: str = "auto",
               log=print, previous_classes: list[str] | None = None) -> Plan:
    """use_claude: 'auto' (Claude if available), 'yes' (must use), 'no' (rules only)."""
    if use_claude != "no":
        ok, why = claude_available()
        if ok:
            try:
                return parse_claude(text, previous_image, previous_classes)
            except Exception as e:  # network, key, quota... -> fall back, but say so
                log(f"(Claude could not be used: {e}. Using the built-in rules instead.)")
        elif use_claude == "yes":
            log(f"(Claude is not available: {why}. Using the built-in rules instead.)")
    return parse_rules(text, previous_image, previous_classes)

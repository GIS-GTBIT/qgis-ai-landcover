"""Checks that plain-English requests are understood correctly (built-in rules, no AI needed).

Run:  D:\\qgis-ai-landcover\\venv\\Scripts\\python.exe tests\\test_nl.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from landcover.nl import parse_rules  # noqa: E402

SAMPLE = "sample.jpg.jpeg"

# (sentence, expected values; "image" is compared by file name)
CASES = [
    ("find roads, trees and water in sample.jpg.jpeg",
     dict(image=SAMPLE, classes=["road", "forest", "waterbody"], method=None)),
    ("Find the forest and water in sample.jpg.jpeg but ignore swimming pools, fast",
     dict(classes=["forest", "waterbody"], method="classic", exclude_pools=True)),
    ("how much forest is in the sample image? open it in qgis",
     dict(image=SAMPLE, classes=["forest"], open_qgis=True, ask_classes=["forest"])),
    ("detect 'solar panel' and roads in sample.jpg.jpeg, more sensitive",
     dict(classes=["solar panel", "road"], sensitivity=-0.04)),
    ("classes: parking lot, tennis court in sample.jpg.jpeg",
     dict(classes=["parking lot", "tennis court"])),
    ("find highways and lakes in sample.jpg.jpeg, 50 cm per pixel",
     dict(classes=["road", "waterbody"], pixel_size=0.5)),
    ("everything except buildings in sample.jpg.jpeg, ignore patches smaller than 100 m2, save as run1",
     dict(classes=["road", "waterbody", "forest", "grass", "bare soil"], min_area_value=100.0,
          min_area_unit="m2", output_name="run1")),
    ("what percentage of sample.jpg.jpeg is water? use the accurate ai with small tiles",
     dict(classes=["waterbody"], method="ai", tile_size=512, ask_classes=["waterbody"])),
    ("don't include pools, find water in sample.jpg.jpeg, resolution of 0.3 m",
     dict(classes=["waterbody"], pixel_size=0.3, exclude_pools=True)),
    ("find vegetation in the Google Earth screenshot sample.jpg.jpeg",
     dict(classes=["forest"])),
    ("remove tiny bits under 30 pixels, find houses in sample.jpg.jpeg without ai",
     dict(classes=["building"], method="classic", min_area_value=30.0, min_area_unit="px")),
    ("help", dict(action="help")),
    ("list images", dict(action="list")),
    ("quit", dict(action="quit")),
]


def main() -> int:
    failed = 0
    for text, want in CASES:
        plan = parse_rules(text)
        got = {k: getattr(plan, k) for k in want}
        if "image" in got and got["image"]:
            got["image"] = Path(got["image"]).name
        ok = got == want
        failed += not ok
        print(("PASS " if ok else "FAIL ") + text + ("" if ok else f"\n     wanted {want}\n     got    {got}"))
    # previous image is reused when none is named
    plan = parse_rules("now find trees, stricter", previous_image="C:/x/previous.png")
    ok = plan.image == "C:/x/previous.png" and plan.sensitivity == 0.05
    failed += not ok
    print(("PASS " if ok else "FAIL ") + "follow-up request re-uses the previous image")
    # "too" keeps the previous classes
    plan = parse_rules("now water too, quick", previous_image="C:/x/p.png", previous_classes=["forest"])
    ok = plan.classes == ["forest", "waterbody"] and plan.method == "classic"
    failed += not ok
    print(("PASS " if ok else "FAIL ") + "'now water too' adds to the previous classes")
    print(f"\n{len(CASES) + 2 - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

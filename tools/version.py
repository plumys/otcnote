"""버전 바꾸기. 파일을 고친 뒤 한 번 실행한다.

    python3 tools/version.py           맞는 값으로 고침
    python3 tools/version.py --check   고치지 않고 맞는지만 봄

휴대폰은 저장해 둔 파일을 먼저 보여 준다. 그래서 파일 주소 뒤에 내용으로 만든 값(?v=...)을 붙이고,
sw.js의 V도 바꿔야 새 내용이 나온다. 고친 것이 없으면 값도 그대로다.
"""
import hashlib, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
short = lambda b: hashlib.sha1(b).hexdigest()[:8]


def plan():
    """값을 맞춘 index.html과 sw.js의 내용"""
    page, sw = ((ROOT / n).read_bytes().decode() for n in ("index.html", "sw.js"))
    fonts, icons = sorted(ROOT.glob("note-*.woff2")), sorted(ROOT.glob("icon-*"))
    for f in [ROOT / "drugs.json", ROOT / "offlabel.json", *fonts, *icons]:
        old, new = re.escape(f.name) + r"\?v=[0-9a-f]{8}", f"{f.name}?v={short(f.read_bytes())}"
        page, sw = re.sub(old, new, page), re.sub(old, new, sw)
    rest = [ROOT / "drugs.json", ROOT / "offlabel.json", ROOT / "manifest.webmanifest", *fonts, *icons]
    v = short(page.encode() + b"".join(f.read_bytes() for f in rest))
    return page, re.sub(r'const V="note-[0-9a-f]{8}"', f'const V="note-{v}"', sw), v


def main():
    page, sw, v = plan()
    todo = [(ROOT / n, t) for n, t in (("index.html", page), ("sw.js", sw)) if (ROOT / n).read_bytes() != t.encode()]
    if "--check" in sys.argv:
        print("버전 맞음" if not todo else "버전이 맞지 않음: python3 tools/version.py 실행")
        return bool(todo)
    for f, t in todo:
        f.write_bytes(t.encode())
    print(f"note-{v}", "고친 파일: " + ", ".join(f.name for f, _ in todo) if todo else "바뀐 것 없음")


if __name__ == "__main__":
    sys.exit(main())

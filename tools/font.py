"""이 노트에 쓰는 글자만 담은 글꼴 세 개(note-400/500/700.woff2)와 제목 글꼴(note-logo.woff2)을 만든다.

    python3 tools/font.py            지금 글꼴에 없는 글자가 있는지만 봄
    python3 tools/font.py --make     다시 만듦. 끝나면 tools/version.py 실행

필요한 것: pip install fonttools brotli (brotli가 없으면 Node로 대신함)
원본(Pretendard 1.3.9, SIL OFL 1.1)은 처음 한 번 GitHub에서 임시 폴더로 받는다.
고친 글꼴에 원래 이름을 쓸 수 없는 조건이라 이름을 "OTC Note Sans"로 바꾼다.
제목 "otcnote"는 Comfortaa Bold(SIL OFL 1.1)에서 그 글자만 남긴 것이고, 이름은 "OTC Note Logo"다.
"""
import io, json, re, subprocess, sys, tempfile, types, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "OTC Note Sans"
sys.stdout.reconfigure(errors="replace")  # 윈도우 명령 창이 못 쓰는 글자는 ?로
WEIGHTS = {400: "Regular", 500: "Medium", 700: "Bold"}
LOGO, LOGO_FONT = "otcnote", "https://raw.githubusercontent.com/alexeiva/comfortaa/4aa21cfb7b018629dcf17aab6220e638411c7164/fonts/TTF/Comfortaa-Bold.ttf"
SIGNS = "ㄱㄲㄳㄴㄵㄶㄷㄸㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅃㅄㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ·…“”‘’–—✓✕×±≥≤½¼¾℃°㎎㎖"
FIRST, LAST = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ", " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
HALF = {9: 8, 10: 8, 11: 8, 14: 13, 15: 13, 16: 13, 19: 18}  # ㅘ를 치는 도중에는 ㅗ가 보인다


def typing(names):
    """이름을 한 글자씩 칠 때 잠깐 나타나는 글자. 예: 타이 -> 타, 탕, 타이"""
    split = lambda c: divmod(ord(c) - 0xAC00, 588) if 0 <= ord(c) - 0xAC00 < 11172 else None
    join = lambda a, v, z=0: chr(0xAC00 + a * 588 + v * 28 + z)
    out = set()
    for name in names:
        for c, nxt in zip(name, name[1:] + " "):
            if not split(c):
                continue
            a, (v, z) = split(c)[0], divmod(split(c)[1], 28)
            out |= {join(a, v)} | ({join(a, HALF[v])} if v in HALF else set())
            if z == 0 and split(nxt) and LAST.find(FIRST[split(nxt)[0]]) > 0:
                out.add(join(a, v, LAST.find(FIRST[split(nxt)[0]])))
    return out


def letters():
    """굵기마다 필요한 글자"""
    data = json.loads((ROOT / "drugs.json").read_text("utf-8"))
    page = re.sub(r"<style>.*?</style>|/\*.*?\*/|<!--.*?-->", "", (ROOT / "index.html").read_text("utf-8"), flags=re.S)
    use = set(json.dumps(data, ensure_ascii=False)) | set((ROOT / "offlabel.json").read_text("utf-8")) | set(page) | {chr(i) for i in range(32, 127)} | set(SIGNS)
    names = [c["title"] for c in data] + [x.get(k) or "" for c in data for part in ("prod", "ing", "herb") for x in c[part] for k in ("ko", "alt")]
    return {400: use | typing(names), 500: use, 700: use, "logo": set(LOGO)}


def need_brotli():
    try:
        import brotli  # noqa
    except ImportError:  # Node에 든 brotli를 대신 부른다
        run = lambda js, b: subprocess.run(["node", "-e", js], input=b, stdout=subprocess.PIPE, check=True).stdout
        m = types.ModuleType("brotli")
        m.MODE_GENERIC, m.MODE_TEXT, m.MODE_FONT, m.error = 0, 1, 2, Exception
        m.compress = lambda b, mode=0, quality=11, lgwin=22, lgblock=0: run(
            "const z=require('zlib'),c=z.constants,d=require('fs').readFileSync(0);process.stdout.write(z.brotliCompressSync(d,{params:{"
            f"[c.BROTLI_PARAM_MODE]:{mode},[c.BROTLI_PARAM_QUALITY]:{quality},[c.BROTLI_PARAM_LGWIN]:{lgwin},[c.BROTLI_PARAM_SIZE_HINT]:d.length}}}}))", b)
        m.decompress = lambda b: run("process.stdout.write(require('zlib').brotliDecompressSync(require('fs').readFileSync(0)))", b)
        sys.modules["brotli"] = m


def originals():
    """Pretendard 원본 폴더. 없으면 필요한 부분만 받는다"""
    repo = Path(tempfile.gettempdir()) / "pretendard-1.3.9"
    folder = repo / "packages/pretendard/dist/public/static/alternative"
    if not (folder / "Pretendard-Regular.ttf").exists():
        git = lambda *a: subprocess.run(["git", *map(str, a)], check=True)
        git("clone", "-q", "--depth", 1, "--branch", "v1.3.9", "--filter=blob:none", "--no-checkout", "https://github.com/orioncactus/pretendard", repo)
        git("-C", repo, "checkout", "-q", "HEAD", "--", "packages/pretendard/dist/public/static/alternative")
    return folder


def make():
    from fontTools import subset
    from fontTools.ttLib import TTFont
    folder = originals()
    for w, chars in letters().items():
        o = subset.Options()
        o.flavor, o.hinting, o.desubroutinize, o.notdef_outline, o.recalc_bounds = "woff2", False, False, True, False
        o.layout_features = ["kern", "mark", "mkmk", "ccmp", "calt", "liga", "locl", "case"]
        o.name_IDs, o.drop_tables = [0, 1, 2, 3, 4, 5, 6, 13, 14], o.drop_tables + ["DSIG"]
        logo = w == "logo"
        f = TTFont(io.BytesIO(urllib.request.urlopen(LOGO_FONT).read()) if logo else folder / f"Pretendard-{WEIGHTS[w]}.ttf", recalcTimestamp=False)
        s = subset.Subsetter(o)
        s.populate(unicodes=[ord(c) for c in chars])
        s.subset(f)
        name = "OTC Note Logo" if logo else NAME
        ps = f"{name.replace(' ', '')}-{w}"
        for n in f["name"].names:
            if n.nameID in (1, 3, 4, 6):
                n.string = {1: name, 3: f"{name} {w}", 4: f"{name} {w}", 6: ps}[n.nameID]
        b = io.BytesIO()
        f.flavor = "woff2"
        f.save(b)
        (ROOT / f"note-{w}.woff2").write_bytes(b.getvalue())
        print(f"note-{w}.woff2", len(chars), "글자", len(b.getvalue()) // 1024, "KB")


def missing():
    """지금 글꼴에 없는 글자. ⅔와 ✕는 원본에도 없어서 기기 기본 글꼴로 보인다"""
    from fontTools.ttLib import TTFont
    out = {}
    for w, chars in letters().items():
        have = TTFont(ROOT / f"note-{w}.woff2").getBestCmap()
        out[w] = sorted(c for c in chars if ord(c) not in have and not c.isspace() and c not in "⅔✕")
    return out


if __name__ == "__main__":
    need_brotli()
    if "--make" in sys.argv:
        make()
    lack = missing()
    print("글꼴에 없는 글자:", "없음" if not any(lack.values()) else {w: "".join(c) for w, c in lack.items() if c})

"""고친 뒤 점검. 저장소 어디서 실행해도 된다.

    python3 tools/check.py            기본 점검 (1-2분). 올리기 전에 항상
    python3 tools/check.py --files    파일과 약 정보만 (몇 초, 브라우저 없이)
    python3 tools/check.py --all      기본 + 모든 분류, 모든 용법 표, 무작위 조작 (10분 안팎). 화면이나 동작을 고쳤을 때
    python3 tools/check.py --speed    느린 휴대폰을 흉내 내 동작마다 걸리는 시간을 잼
    python3 tools/check.py --shot     폭마다 화면을 찍어 임시 폴더에 둠. 디자인을 고쳤을 때 눈으로 볼 것

필요한 것: pip install playwright 와 크롬(깔려 있는 크롬이나 Edge를 찾아 쓴다. 없으면 playwright install chromium)
실제 아이폰은 여기서 시험할 수 없다. 움직임의 느낌은 주인이 휴대폰에서 봐야 한다.
"""
import base64, functools, http.server, json, os, random, re, shutil, subprocess, sys, tempfile, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(errors="replace")  # 윈도우 명령 창이 못 쓰는 글자는 ?로
FAILED, ERRORS = [], []


def ok(name, good, detail=""):
    print(("  통과  " if good else "!!실패  ") + name + ("" if good or detail == "" else f"  -> {detail}"), flush=True)
    if not good:
        FAILED.append(name)


# ---------------------------------------------------------------- 파일과 약 정보
def files():
    print("[파일]")
    import version
    page, sw, _ = version.plan()
    ok("버전 값이 맞음 (아니면 tools/version.py 실행)", (page, sw) == ((ROOT / "index.html").read_text("utf-8"), (ROOT / "sw.js").read_text("utf-8")))
    saved = set(re.findall(r'"([^"?]+)(?:\?v=\w+)?"', re.search(r"F=\[(.*?)\]", sw)[1]))
    used = set(re.findall(r'(?:href|src|url|fetch)[=(]"?([\w.-]+\.(?:json|woff2|png|svg|webmanifest))', page)) | set(re.findall(r'"src": "([^"]+)"', (ROOT / "manifest.webmanifest").read_text("utf-8")))
    ok("화면이 쓰는 파일이 모두 휴대폰 저장 목록(sw.js)에 있음", used | {"index.html"} <= saved, used - saved)
    ok("저장 목록의 파일이 모두 있음", all((ROOT / f).exists() for f in saved), [f for f in saved if not (ROOT / f).exists()])
    guide = (ROOT / "AGENTS.md").read_text("utf-8")
    here = [f.name for d in (ROOT, ROOT / "tools") for f in d.iterdir() if f.is_file() and not f.name.startswith(".")]
    named = guide.replace("icon-180/192/512.png", "icon-180.png icon-192.png icon-512.png").replace("note-400/500/700.woff2", "note-400.woff2 note-500.woff2 note-700.woff2")
    ok("안내서(AGENTS.md)에 모든 파일이 적혀 있음", all(n in named for n in here), [n for n in here if n not in named])
    ok("올리면 안 되는 파일 없음 (책 PDF 등)", not [n for n in here if n.lower().endswith((".pdf", ".zip", ".docx", ".hwp"))])

    ok("안내서와 README에 여는 중괄호 두 개나 중괄호+%가 없음 (GitHub Pages가 명령으로 읽다 실패함)", not [f.name for f in ROOT.glob("*.md") if re.search(r"\{[{%]", f.read_text("utf-8"))])
    if shutil.which("git") and (ROOT / ".git").exists():
        who = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%h %ae %ce"], capture_output=True, text=True).stdout.splitlines()
        bad = [w.split()[0] for w in who if any("noreply" not in m for m in w.split()[1:])]
        ok("커밋의 이메일이 모두 noreply 주소임 (누구나 볼 수 있음)", not bad, bad[:5])

    print("[속도와 화면 규칙]")  # 안내서의 '느려지지 않게', '고치다 걸렸던 것'
    css = re.sub(r"/\*.*?\*/", "", "".join(re.findall(r"<style>(.*?)</style>", page, re.S)), flags=re.S)
    js = "".join(re.findall(r"<script>(.*?)</script>", page, re.S))
    frames = "".join(re.findall(r"@keyframes [\w-]+\{((?:[^{}]*\{[^{}]*\})*)", css))
    moved = {x.split()[0].replace("!important", "") for m in re.findall(r"transition(?:-property)?:([^;}]+)", css) for x in re.split(r",(?![^(]*\))", m)}
    moved |= set(re.findall(r"[{;]\s*([\w-]+):", frames)) | {k for m in re.findall(r"animate\(.{0,200}", js, re.S) for k in re.findall(r"\b(height|width|top|left|right|bottom|margin|padding)\s*:", m)}
    extra = moved - {"transform", "opacity", "visibility", "color", "background-color", "none"}
    ok("움직이는 것은 transform, opacity, 색뿐", not extra, extra)
    rules = lambda prop: [s.split("}")[-1].strip() for s in re.findall(r"([^{}]*)\{[^{}]*(?<![\w-])" + prop + ":", css)]
    ok("will-change는 검색창 판(.cap)에만", rules("will-change") == [".cap"], rules("will-change"))
    ok("흐림(backdrop-filter)은 위에 붙은 줄에만", all("stuck" in s or "pin" in s for s in rules("backdrop-filter")), rules("backdrop-filter"))
    touch = re.sub(r"@media\s*\(hover:hover\)\s*\{(?:[^{}]*\{[^{}]*\})*\s*\}", "", css)
    ok("호버 색은 @media(hover:hover) 안에만", ":hover" not in touch)
    ok("브라우저가 화면 위치를 옮기지 못하게 막아 둠 (overflow-anchor:none)", "overflow-anchor:none" in css)
    dark = {n: re.search(rf"--{n}:light-dark\(#\w+,#(\w{{6}})", css)[1] for n in ("bg", "glass", "line", "rule", "gray")}
    ok("어두운 화면의 배경은 bija와 같은 #0e0e10이고 휴대폰 위쪽 줄도 같음. 선은 푸른 기가 없는 회색", dark["bg"] == dark["glass"] == "0e0e10" and all(dark[n][:2] == dark[n][2:4] == dark[n][4:] for n in ("line", "rule", "gray")) and f'content="#{dark["bg"]}" media="(prefers-color-scheme:dark)"' in page, dark)
    import backup, font
    app = json.loads((ROOT / "manifest.webmanifest").read_text("utf-8"))
    ok("제목, 탭 이름, 앱 이름이 같고, 제목 글꼴에 그 글자가 들어 있음", re.search(rf"<h1><button[^>]*>{font.LOGO}</button></h1>", page) and all(s in page for s in (f"<title>{font.LOGO}</title>", f'app-title" content="{font.LOGO}"')) and app["name"] == app["short_name"] == font.LOGO)
    ok("GitHub 첫 화면, 안내서, 백업의 이름도 제목과 같음", all(t.startswith(font.LOGO + " ") for t in (backup.VIEW, backup.README)) and all((ROOT / f).read_text("utf-8").split("\n")[0].startswith(f"# {font.LOGO}") for f in ("README.md", "AGENTS.md")))
    ok("원문 링크 옆에 기관 이름 표시(식약처)가 없음", "식약처" not in page)
    ok("검색창에 안내 글(placeholder)이 없음", "placeholder" not in page)

    print("[약 정보]")
    data = json.loads((ROOT / "drugs.json").read_text("utf-8"))
    cards, refs = {}, []
    twice = []
    for c in data:
        for part in ("prod", "ing", "herb"):
            for x in c[part]:
                if set(x) - {"id", "g", "p", "by"}:
                    twice += [x["id"]] if x["id"] in cards else []
                    cards[x["id"]] = (part, x)
                else:
                    refs.append(x["id"])
    get = lambda part: [x for p, x in cards.values() if p == part]
    prod, ing, herb = get("prod"), get("ing"), get("herb")
    print(f"        상품 {len(prod)}, 성분 {len(ing)}, 한약 {len(herb)}, 모두 {len(cards)}")
    ok("분류 번호가 차례대로", [c["no"] for c in data] == list(range(1, len(data) + 1)))
    ok("같은 id로 내용을 두 번 쓰지 않음", not twice, twice[:5])
    ok("다른 분류에서 가리키는 약이 모두 있음", all(r in cards for r in refs), [r for r in refs if r not in cards][:5])
    need = {"prod": {"ko", "g", "ing", "dose", "age", "say", "key"}, "ing": {"en", "ko", "say"}, "herb": {"ko", "comp", "use", "dose", "say", "key"}}
    ok("꼭 있어야 하는 칸이 있음", not (lack := [(i, need[p] - set(x)) for i, (p, x) in cards.items() if need[p] - set(x)]), lack[:3])
    shape = [i for i, (p, x) in cards.items() if any(len(s) not in (2, 3) or len(s) == 3 and s[2] != "max" for s in x.get("dose", []))
             or any(s[0] not in "yn" or len(s) not in ((4,) if p == "ing" else (2, 3)) for s in x["say"]) or any(len(k) not in (2, 3) or len(k) == 3 and k[2] not in (0, 1) for f in ("key", "warn") for k in x.get(f, []))]
    ok("용법 표, 복약지도, 주의사항의 모양", not shape, shape[:5])
    text = {i: json.dumps({k: v for k, v in x.items() if k not in ("id", "src")}, ensure_ascii=False) for i, (_, x) in cards.items()}
    for name, rx in (("범위에 물결표(~)를 쓰지 않음", "~"), ("'~세요' 말투를 쓰지 않음", "세요"), ("책, 챕터, 장, 쪽이라는 말이 없음", r"챕터|책|\d장\b|\d쪽")):
        ok(name, not (hit := [i for i, t in text.items() if re.search(rx, t)]), hit[:5])
    ok("분류 이름에 괄호가 없음", not [c["title"] for c in data if "(" in c["title"]])
    unit = r"(?i)(?:mg|mcg|ml|iu|kg|g)(?![a-z])"
    ok("상품명은 한글만, 성분 이름은 영어만 (생약은 한글)", not (hit := [x["ko"] for x in prod if re.search("[A-Za-z]{2}", re.sub(unit, "", x["ko"]))] + [x["en"] for x in ing if re.search("[가-힣]", x["en"]) and x["en"].split("-")[0] != x["ko"] and not re.fullmatch(r"[A-Za-z' -]+ \([가-힣]+\)", x["en"])]), hit[:5])

    print("[대원칙: 목록 말고는 약학정보원의 허가사항만]")  # 안내서 맨 앞의 대원칙
    PAGE, INFO = "https://www.health.kr/drug/", "https://www.health.kr/drug-info/ingredient/"
    ok("출처는 약학정보원뿐", not (hit := [x.get("ko") for x in prod + herb if x.get("src", PAGE)[:len(PAGE)] != PAGE] + [x["en"] for x in ing if x.get("src", INFO)[:len(INFO)] != INFO]), hit[:5])
    ok("출처가 없는 상품과 한약은 내용도 비어 있음", not (hit := [x["ko"] for x in prod + herb if not x.get("src") and any(x.get(k) for k in ("dose", "age", "say", "key", "warn", "dn", "comp", "use", "mf", "ref"))]), hit[:5])
    ok("성분의 계열과 약리기전은 약학정보원 성분정보 주소(src)가 있을 때만 (책에서 채운 약리기전 mb는 빼고)", not (hit := [x["en"] for x in ing if (x.get("moa") and not x.get("mb") or x.get("cls")) and not x.get("src")]), hit[:5])
    base = {i: x for i, (p, x) in cards.items() if p == "prod" and x.get("src") and len(x["ing"]) == 1}
    # mo: 그 성분 하나만 든 상품의 id, 노트에 없는 상품이면 [이름, 주소]
    from_ = lambda x, m: m in base and base[m]["ing"][0][0] == x["id"] if isinstance(m, str) else len(m) == 2 and m[1].startswith(PAGE)
    ok("약리기전의 근거(mo)는 그 성분 하나만 든 상품", not (hit := [(x["en"], m) for x in ing for m in x.get("mo", []) if not x.get("moa") or not from_(x, m)]), hit[:3])
    # mb: 책에서 채운 약리기전의 근거. [[인쇄된 쪽, 책에서 찾을 말], ...]
    page = lambda m: isinstance(m, list) and len(m) == 2 and type(m[0]) is int and 0 < m[0] < 689 and isinstance(m[1], str) and m[1].strip()
    ok("책에서 채운 약리기전(mb)은 쪽과 찾을 말이 있고 다른 근거(mo)와 섞이지 않음", not (hit := [x["en"] for x in ing if "mb" in x and not (x.get("moa") and "mo" not in x and isinstance(x["mb"], list) and x["mb"] and all(map(page, x["mb"])))]), hit[:5])
    # co: 계열이 적힌 상품, mk: 약리기전을 그 이름에서 채운 상품. KPIC 약효분류는 상품 원문에만 나온다
    has = lambda m, i: cards.get(m, " ")[0] == "prod" and cards[m][1].get("src") and i in [a for a, *_ in cards[m][1]["ing"]]
    ok("계열에는 그 약효분류가 적힌 상품(co)이 있고, 그 성분이 든 상품임", not (hit := [x["en"] for x in ing if bool(x.get("cls")) != bool(x.get("co")) or not all(has(m, x["id"]) for m in x.get("co", []))]), hit[:5])
    ok("약효분류 이름으로 채운 약리기전(mk)은 계열의 근거(co)와 같은 상품이고 다른 근거(mo, mb)와 섞이지 않음", not (hit := [x["en"] for x in ing if "mk" in x and not (x.get("moa") and x["mk"] and set(x["mk"]) <= set(x.get("co", [])) and not {"mo", "mb"} & set(x))]), hit[:5])
    # 목록의 출처. p: 책에 인쇄된 쪽, by: 책의 쪽이 없는 성분이 여기 있는 까닭이 된 상품
    spot = [(c["no"], part, x, {y["id"] for y in c["prod"]}) for c in data for part in ("prod", "ing", "herb") for x in c[part]]
    right = lambda p: isinstance(p, list) and p and all(type(q) is int and 0 < q < 689 for q in p) and p == sorted(set(p))
    ok("목록의 쪽(p)은 쪽 번호를 작은 것부터 적음", not (hit := [(n, x["id"]) for n, _, x, _ in spot if "p" in x and not right(x["p"])]), hit[:5])
    span = [(min(v), max(v)) for v in ([q for m, _, x, _ in spot if m == c["no"] and right(x.get("p")) for q in x["p"]] for c in data) if v]
    ok("분류의 차례와 쪽의 차례가 같음 (다른 분류의 쪽을 잘못 적지 않았는지)", all(a[1] < b[0] for a, b in zip(span, span[1:])), [(a, b) for a, b in zip(span, span[1:]) if a[1] >= b[0]][:3])
    ok("성분은 자리마다 쪽(p)이나 그 성분이 든 같은 분류의 상품(by) 가운데 하나가 있음", not (hit := [(n, x["id"]) for n, part, x, here in spot if part == "ing" and ("p" in x) == ("by" in x) or "by" in x and not (part == "ing" and x["by"] in here and has(x["by"], x["id"]))]), hit[:5])
    bare = {part: sum(1 for _, t, x, _ in spot if t == part and "p" not in x) for part in ("prod", "herb")}
    ok("쪽을 적어 두지 않은 상품과 한약의 개수가 안내서와 같음", not any(bare.values()) or f"상품 {bare['prod']}곳, 한약 {bare['herb']}곳" in guide, bare)
    ok("약리기전은 화살표(→)로 짧게 (80자 안, 마침표로 끝내지 않음)", not (hit := [(x["en"], len(x["moa"])) for x in ing if x.get("moa") and (len(x["moa"]) > 80 or re.search(r"->|=>|→(?! )|(?<! )→|\.$|prostaglandin", x["moa"]))]), hit[:5])
    kpic = [x for x in ing if "moa" in x and "mb" not in x]  # 책의 생약 설명은 작용만 적힌 것이 많아 뺀다
    ok("약학정보원에서 채운 약리기전은 대부분 화살표가 있음", sum("→" in x["moa"] for x in kpic) > .9 * len(kpic))
    ok("성분의 복약지도는 줄마다 그 성분 하나만 든 상품의 허가사항이 근거", not (hit := [(x["en"], s[1]) for x in ing for s in x["say"] if s[3] not in base or base[s[3]]["ing"][0][0] != x["id"]]), hit[:3])
    ok("상품에 든 성분은 모두 카드가 있음", not (lost := {a for x in prod for a, *_ in x["ing"] if cards.get(a, " ")[0] not in ("ing", "herb")}), list(lost)[:5])
    away = [(c["no"], cards[p["id"]][1]["ko"], a) for c in data for p in c["prod"] for a, *_ in cards[p["id"]][1]["ing"] if cards[a][0] == "ing" and a not in {x["id"] for x in c["ing"]}]
    ok("그 성분이 상품과 같은 분류에도 있음", not away, away[:3])
    guess = r"따로 적은|일반적으로|로 보임|으로 봄|계산한 값|계산값|추정|짐작|(?<![가-힣])아마(?![가-힣])|같은 종류|허가사항에 없는|허가 정보에는 없|때문에 적은"
    # 약리기전의 "~로 보임, 추정됨"은 원문에 있는 말이라 보지 않는다
    ok("짐작하거나 덧붙였다는 말이 없음", not (hit := [x.get("ko") for i, (_, x) in cards.items() if re.search(guess, text[i].replace(json.dumps(x.get("moa", ""), ensure_ascii=False), ""))]), hit[:5])
    left = [x["ko"] for x in prod + herb if x.get("src") and not x.get("ok")]
    ok("출처가 있는 상품과 한약은 모두 원문과 문장마다 대조함 (끝나면 tools/source.py --done 이름)", not left, (len(left), left[:5]))
    print(f"        대조한 상품 {sum('ok' in x for x in prod)}개, 한약 {sum('ok' in x for x in herb)}개. 약리기전을 채운 성분 {sum('moa' in x for x in ing)}/{len(ing)} (그 가운데 책에서 {sum('mb' in x for x in ing)})")

    blank = [x["ko"] for x in prod + herb if not x.get("src")]
    ok("출처가 없는 약에는 확인 필요 표시(chk)가 있음", all(x.get("src") or x.get("chk") for x in prod + herb))
    ok("안내서의 '아직 확인하지 못한 것'과 같음", all(n in guide for n in blank), [n for n in blank if n not in guide])
    lack = {k: sum(1 for x in ing if x.get("src") and not x.get(k)) for k in ("cls", "moa")}
    ok("안내서에 적힌 계열과 약리기전의 미확인 개수가 맞음", f"계열 {lack['cls']}개, 약리기전 {lack['moa']}개" in guide, lack)
    none, mb = [x["en"] for x in ing if not x.get("moa")], sum("mb" in x for x in ing)
    ok("약리기전이 미확인인 성분의 이름과 책에서 채운 개수가 안내서와 같음", all(n in guide for n in none) and f"모두 {len(none)}개" in guide and f"약리기전 {mb}개는" in guide, (len(none), mb, [n for n in none if n not in guide][:5]))
    print("[오프라벨: 허가사항이 아닌 내용은 offlabel.json에만]")  # 안내서의 '오프라벨'
    raw = (ROOT / "offlabel.json").read_text("utf-8")
    more = json.loads(raw)
    title = lambda i: cards[i][1].get("en") or cards[i][1]["ko"]
    ok("한 줄에 하나씩 적음", raw == "[\n" + ",\n".join(json.dumps(o, ensure_ascii=False, separators=(",", ":")) for o in more) + "\n]\n")
    ok("약 정보에 있는 약이고 이름(name)이 카드와 같음", not (hit := [(o.get("id"), o.get("name")) for o in more if o.get("id") not in cards or o.get("name") != title(o["id"])]), hit[:5])
    link = lambda s: isinstance(s, list) and len(s) == 2 and str(s[0]).strip() and re.match(r"https?://[^/\s]+\S*$", str(s[1]))
    ok("용도(use), 근거의 이름과 주소(src), 확인한 날(ok)이 모두 있고 모르는 칸이 없음", not (hit := [o.get("name") for o in more if set(o) - {"id", "name", "use", "how", "note", "src", "ok"} or not str(o.get("use", "")).strip()
        or not (isinstance(o.get("src"), list) and o["src"] and all(map(link, o["src"]))) or not re.fullmatch(r"20\d\d-\d\d-\d\d", str(o.get("ok")))]), hit[:5])
    ok("물결표(~)와 '~세요' 말투가 없음", not (hit := [o.get("name") for o in more if re.search("~|세요", " ".join(str(o.get(k, "")) for k in ("use", "how", "note")))]), hit[:5])
    ok("허가사항 쪽(drugs.json)에는 오프라벨이라는 말이 없음", not (hit := [i for i, t in text.items() if re.search(r"(?i)오프\s?라벨|off[\s-]?label", t)]), hit[:5])
    print(f"        오프라벨 {len(more)}개, 카드 {len({o['id'] for o in more})}개")
    return data, cards


# ---------------------------------------------------------------- 브라우저
def launch(p, out=False):
    """깔려 있는 크롬을 찾아 연다. out: 바깥 인터넷에 나가야 할 때(환경의 프록시를 쓴다)"""
    tries = [{}, {"channel": "chrome"}, {"channel": "msedge"}] + [{"executable_path": c} for c in (os.environ.get("CHROME_PATH"), *map(shutil.which, ("google-chrome", "chromium", "chrome", "chromium-browser"))) if c]
    for t in tries:
        try:
            return p.chromium.launch(args=[] if out else ["--no-proxy-server"], **t)
        except Exception as e:
            last = e
    raise SystemExit(f"크롬을 열지 못함. playwright install chromium 을 실행하거나 CHROME_PATH에 크롬 위치를 적을 것\n{str(last)[:300]}")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(folder):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://localhost:{s.server_port}/", s


def view(b, url, w=390, h=844, wait=1000, **kw):
    """화면을 연다. 스크립트 오류는 ERRORS에 모인다"""
    kw.setdefault("has_touch", w < 900)
    g = (b if hasattr(b, "new_page") and not hasattr(b, "new_context") else b.new_context(viewport={"width": w, "height": h}, **kw)).new_page()
    g.on("pageerror", lambda e: ERRORS.append(str(e)))
    g.goto(url)
    g.wait_for_selector("#out h5, #out details")
    g.wait_for_timeout(wait)
    return g


STATE = """()=>({cls:document.getElementById('hd').className,at:document.activeElement.id,q:document.getElementById('q').value,cnt:document.getElementById('cnt').textContent,
 y:Math.round(scrollY),right:Math.round(document.querySelector('.cap').getBoundingClientRect().right)})"""
# 끝까지 내려서 카드를 모두 만들게 한다(아래쪽 카드는 다가가야 생긴다)
TO_END = """async()=>{let n=-1,same=0;while(same<4){scrollTo(0,1e7);await new Promise(r=>setTimeout(r,70));const m=document.querySelectorAll('details[id],h5').length;if(m===n)same++;else{same=0;n=m}}scrollTo(0,0)}"""
CLIPPED = """()=>[...document.querySelectorAll('.dose')].filter(d=>{const D=d.getBoundingClientRect();return [...d.children].some(e=>{const r=document.createRange();r.selectNodeContents(e.querySelector('b'));
 const x=r.getBoundingClientRect(),y=e.getBoundingClientRect();return x.right>y.right+.5||y.right>D.right+.5})}).map(d=>d.closest('details').id)"""
# 상품마다 펼친 카드와 같은 폭의 포함 성분 칸을 만들어, 이름이나 함량이 낱말 가운데에서 끊긴 것을 찾는다
BROKEN = """async()=>{const D=await(await fetch('drugs.json')).json(),N={},bad=[],box=document.createElement('div');
 for(const c of D)for(const x of[...c.ing,...c.herb])if(x.en||x.ko)N[x.id]=x.en||x.ko;
 box.innerHTML='<div class="gb"><div class="gi"><details open><summary></summary><div class="in"><div><div class="chips"></div></div></div></details></div></div>';
 document.getElementById('out').prepend(box);const chips=box.querySelector('.chips');
 for(const c of D)for(const p of c.prod){if(!p.ing)continue;chips.innerHTML=p.ing.map(([i,a])=>`<a href="#">${N[i]}${a?` <b>${a}</b>`:''}</a>`).join('');
  for(const t of[...chips.querySelectorAll('a,b')].flatMap(e=>[...e.childNodes]).filter(n=>n.nodeType===3))
   for(const m of t.data.matchAll(/[^\\s·/()-]+/g)){const r=document.createRange();r.setStart(t,m.index);r.setEnd(t,m.index+m[0].length);
    if(new Set([...r.getClientRects()].map(q=>Math.round(q.top))).size>1)bad.push(p.ko+': '+m[0])}}
 box.remove();return bad}"""
# 이어 찍은 그림들에서, 바로 앞 그림과 가장 크게 달라진 값(0-255)
DIFF = """async L=>{const P=[];for(const s of L){const i=await createImageBitmap(await(await fetch('data:image/png;base64,'+s)).blob()),c=new OffscreenCanvas(i.width,i.height).getContext('2d');
 c.drawImage(i,0,0);P.push(c.getImageData(0,0,i.width,i.height).data)}return P.slice(1).map((a,n)=>{let m=0;for(let i=0;i<a.length;i++)m=Math.max(m,Math.abs(a[i]-P[n][i]));return m})}"""
# 바뀌기 전, 넘어가는 중(여럿), 바뀐 뒤의 그림에서 [처음 장면이 바뀌기 전과 다른 점의 수, 중간의 색이 앞뒤 두 색의 사이를 벗어난 점의 수]
BLEND = """async L=>{const P=[];for(const s of L){const i=await createImageBitmap(await(await fetch('data:image/png;base64,'+s)).blob()),c=new OffscreenCanvas(i.width,i.height).getContext('2d');
 c.drawImage(i,0,0);P.push(c.getImageData(0,0,i.width,i.height).data)}const a=P[0],z=P.at(-1);let d=0,o=0;
 for(let i=0;i<a.length;i++){d+=Math.abs(P[1][i]-a[i])>24;for(const m of P.slice(1,-1))o+=m[i]<Math.min(a[i],z[i])-24||m[i]>Math.max(a[i],z[i])+24}return [d,o]}"""
SPILL = "document.documentElement.scrollWidth-innerWidth"
click = lambda g, js: g.evaluate(f"()=>{{{js}.click()}}")
GROUPS = "[...document.querySelectorAll('[data-g]')]"


def first_screen(b, url, cards):
    print("[첫 화면]")
    outside = []
    x = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    x.on("request", lambda r: outside.append(r.url) if "localhost" not in r.url and not r.url.startswith("data:") else None)
    g = view(x, url)
    ok("약 개수", g.inner_text("#cnt") == f"전체 {len(cards)}개", g.inner_text("#cnt"))
    ok("모두 접힌 채 시작", g.evaluate("!document.querySelector('#out details')&&" + GROUPS + ".every(b=>b.getAttribute('aria-expanded')==='false')"))
    ok("글꼴 세 굵기와 제목 글꼴이 모두 나옴", g.evaluate("['400 Sans','500 Sans','700 Sans','700 Logo'].every(w=>[...document.fonts].some(f=>f.weight==w.slice(0,3)&&f.family.includes(w.slice(4))&&f.status==='loaded'))"))
    ok("바깥 사이트에서 받는 것이 없음", not outside, outside[:3])


def widths(b, url, data, everything=False):
    print("[폭과 잘림]")
    long = sorted(data, key=lambda c: -len(c["title"]))[:3]
    for w, h, dark in ((390, 844, 0), (320, 640, 0), (820, 1100, 0), (1180, 800, 0), (390, 844, 1)):
        g, bad = view(b, url, w, h, color_scheme="dark" if dark else "light"), []
        if not dark:
            cut = g.evaluate(BROKEN)
            ok(f"폭 {w}: 포함 성분의 이름과 함량이 낱말 가운데에서 끊기지 않음", not cut, (len(cut), cut[:3]))
        for no in [""] + [str(c["no"]) for c in (data if everything and w == 320 else long)]:
            g.select_option("#ch", no)
            g.wait_for_timeout(350)
            g.evaluate("()=>" + GROUPS + "[0]?.click()")  # 소분류 없이 바로 카드가 나오는 분류도 있다
            g.wait_for_timeout(350)
            if everything and w == 320:
                g.evaluate(TO_END)
                g.wait_for_timeout(500)  # 보기 줄이 제자리로 미끄러져 돌아온 뒤에 잰다
            r = g.evaluate("[" + SPILL + ",Math.round(document.getElementById('ch').getBoundingClientRect().right),(a=>a.length-new Set(a).size)([...document.querySelectorAll('details[id]')].map(e=>e.id))]")
            clip = g.evaluate(CLIPPED)
            if r[0] > 0 or r[1] > w or r[2] or clip:
                bad.append((no, r, clip[:2]))
        ok(f"폭 {w}{' 어두운 화면' if dark else ''}: 옆으로 넘치거나 잘리거나 겹치는 카드 없음", not bad, bad[:3])


def search(b, url, cards):
    print("[검색]")
    g = view(b, url, is_mobile=True)
    st, wait, tap = (lambda: g.evaluate(STATE)), g.wait_for_timeout, g.touchscreen.tap
    all_ = f"전체 {len(cards)}개"
    closed = lambda s: "open" not in s["cls"] and s["at"] != "q" and s["right"] < 62
    MAG = (38, 34)  # 제목 옆 돋보기 자리

    def step(name, good, after=600):
        wait(after)
        s = st()
        ok(name, good(s), s)

    tap(*MAG); step("돋보기를 누르면 늘어남", lambda s: "open" in s["cls"] and s["at"] == "q" and s["right"] > 360)
    tap(*MAG); step("다시 누르면 닫힘", closed)
    tap(*MAG); wait(500); g.keyboard.type("타이레놀", delay=50); step("치면 바로 찾음", lambda s: "결과" in s["cnt"])
    tap(*MAG); step("검색어가 있어도 닫히고 비워짐", lambda s: closed(s) and s["q"] == "" and s["cnt"] == all_)
    tap(*MAG); wait(500); g.keyboard.type("a"); wait(300); g.keyboard.press("Enter"); step("Enter를 치면 열린 채 결과를 봄", lambda s: "open" in s["cls"] and s["at"] != "q")
    tap(*MAG); step("그 상태에서 눌러도 닫힘", closed)
    # 아이폰은 손을 떼기 전에 입력칸의 초점이 먼저 풀리기도 한다
    ev = "(n)=>document.getElementById('mag').dispatchEvent(new PointerEvent(n,{bubbles:true,pointerId:1,pointerType:'touch',button:0}))"
    tapjs = "()=>document.getElementById('mag').dispatchEvent(new MouseEvent('click',{bubbles:true,detail:1}))"
    tap(*MAG); wait(500); g.evaluate(ev, "pointerdown"); g.evaluate("document.getElementById('q').blur()"); g.evaluate(ev, "pointerup"); g.evaluate(tapjs); step("초점이 먼저 풀려도 닫힘", closed)
    g.evaluate(ev, "pointerdown"); step("손이 닿는 순간 움직이기 시작", lambda s: "open" in s["cls"] and s["right"] > 62, 90)
    g.evaluate(ev, "pointercancel"); step("손을 끌어 취소하면 원래대로", closed)
    g.evaluate("scrollTo(0,700)"); step("스크롤하면 작은 돋보기가 나옴", lambda s: "stuck" in s["cls"] and "nav" in s["cls"])
    tap(18, 24); step("작은 돋보기로 그 자리에서 열림", lambda s: s["at"] == "q" and s["y"] == 700)
    tap(*MAG); step("그 자리에서 닫힘", lambda s: s["y"] == 700 and s["at"] != "q" and "nav" in s["cls"])
    tap(18, 24); wait(500); g.keyboard.type("비타민", delay=50); step("찾으면 맨 위로", lambda s: s["y"] == 0 and "결과" in s["cnt"])
    tap(*MAG); wait(500)
    for _ in range(7):
        tap(*MAG); wait(70)
    step("빠르게 여러 번 눌러도 어긋나지 않음", lambda s: ("open" in s["cls"]) == (s["at"] == "q") == (s["right"] > 360))
    g = view(b, url, 1180, 800)
    g.focus("#mag"); g.keyboard.press("Enter"); g.wait_for_timeout(500); a = g.evaluate(STATE)
    g.keyboard.type("abc"); g.wait_for_timeout(300); g.keyboard.press("Shift+Tab"); g.keyboard.press("Enter"); g.wait_for_timeout(600); z = g.evaluate(STATE)
    ok("키보드로 열고 닫기", a["at"] == "q" and "open" not in z["cls"] and z["q"] == "", (a, z))

    cho = lambda t: "".join("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"[(ord(c) - 0xAC00) // 588] if "가" <= c <= "힣" else c for c in t)
    part = lambda k: [(i, x) for i, (p, x) in cards.items() if p == k]
    ask = [(x["ko"], i) for i, x in part("prod")[::60] + part("herb")[::12]] + [(x["en"], i) for i, x in part("ing")[::45]] + [(cho(re.sub(r"[^가-힣]", "", x["ko"])), i) for i, x in part("prod")[::90]]
    lost = []
    for q, i in ask:
        g.fill("#q", q); g.wait_for_timeout(260); g.evaluate(TO_END)
        if not g.evaluate("i=>!!document.getElementById(i)", i):
            lost.append((q, i))
    ok(f"이름, 영어, 초성으로 찾기 {len(ask)}가지", not lost, lost[:4])
    g.fill("#q", "없는약이름"); g.wait_for_timeout(300)
    ok("없는 이름은 0개", "0개" in g.inner_text("#cnt"), g.inner_text("#cnt"))

    # 닫히는 움직임을 멈춰 세워 한 장면씩 찍는다. 원의 왼쪽은 처음부터 끝까지, 원 전체는 판이 도착한 뒤로(0.36초부터) 갑자기 달라지는 장면이 없어야 한다
    for scale, name in ((3, "아이폰"), (1.25, "PC")):
        g = view(b, url, wait=500, device_scale_factor=scale)
        g.click("#mag"); g.wait_for_timeout(700)
        g.evaluate("()=>{document.getElementById('mag').click();window.A=document.getAnimations();A.forEach(a=>a.pause())}")
        def film(w, times):
            L = []
            for t in times:
                g.evaluate("t=>A.forEach(a=>{a.currentTime=t})", t)
                L.append(base64.b64encode(g.screenshot(clip={"x": 10, "y": 6, "width": w, "height": 56})).decode())
            return max(g.evaluate(DIFF, L))
        r = film(26, (0, 90, 180, 270, 359, 370, 480, 599)), film(56, [361 + i * 1000 / 60 for i in range(15)])
        ok(f"닫힐 때 원이 깜빡이지 않음 ({name} 화면)", max(r) <= 8, r)
        g.context.close()


LEFT = "document.querySelectorAll('#out .mv,#out .go,#out .end,#out .shut,#out .off').length"


def folding(b, url):
    print("[펼치고 접기]")
    g = view(b, url)
    g1 = GROUPS + "[1]"
    want = g.evaluate("+" + g1 + ".querySelector('span').textContent")
    click(g, g1); g.wait_for_timeout(500)
    ok("소분류를 펼치면 카드가 모두 나옴", g.evaluate("document.querySelectorAll('#out details[id]').length") == want)
    card = "document.querySelector('#out details>summary')"
    click(g, card); g.wait_for_timeout(500)
    ok("약을 펼치면 내용이 나옴", g.evaluate("(d=>d.open&&d.children[1].textContent.length>20)(document.querySelector('#out details'))"))
    grey = g.evaluate("[...new Set([...document.querySelectorAll('button,summary,select')].filter(e=>!/, 0\\)$/.test(getComputedStyle(e).webkitTapHighlightColor)).map(e=>e.id||e.tagName))]")
    ok("누를 때 휴대폰이 씌우는 회색 네모가 없음 (약 제목, 소분류, 단추)", not grey, grey)
    click(g, card); g.wait_for_timeout(500); click(g, g1); g.wait_for_timeout(500)
    ok("접으면 깨끗이 사라짐", g.evaluate("[document.querySelectorAll('#out details').length," + LEFT + "]") == [0, 0])
    click(g, "document.getElementById('tog')"); g.wait_for_timeout(900)
    a = g.evaluate("[...document.querySelectorAll('#out details[id]')].every(d=>d.open)&&document.querySelectorAll('#out details').length>3")
    click(g, "document.getElementById('fold')"); g.wait_for_timeout(700)
    ok("모두 펼치기와 모두 접기", a and g.evaluate("document.querySelectorAll('#out details').length") == 0)

    # 위에 붙은 제목을 눌러 긴 소분류를 접을 때: 제목이 화면에 남고 빈자리가 없어야 한다
    pinned = """()=>{const y=document.getElementById('fil').getBoundingClientRect().bottom;return [...document.querySelectorAll('h5.sk')].filter(h=>{const r=h.getBoundingClientRect();return r.top<y+2&&r.bottom>y+30}).map(h=>h.firstElementChild.dataset.g)[0]}"""
    where = """x=>{const b=[...document.querySelectorAll('[data-g]')].find(b=>b.dataset.g===x),r=b.getBoundingClientRect(),X=r.left+30;
      return [Math.round(r.top),[innerHeight-30,innerHeight*.75,innerHeight/2].every(y=>{const e=document.elementFromPoint(X,y);return e?.closest('section')&&!e.closest('.off>.gb')})||scrollY+innerHeight>=document.documentElement.scrollHeight-2]}"""
    ing = "document.querySelector('[data-k=ing]')"
    opened = [ing, "document.getElementById('tog')"], "scrollBy(0,2500)"
    last = [ing, GROUPS + ".at(-1)"], "scrollTo(0,1e6)"
    for w, h in ((390, 844), (1180, 800)):
        for name, (steps, scroll) in (("모두 펼친 뒤 첫 소분류", opened), ("목록 맨 끝 소분류", last)):
            g = view(b, url, w, h)
            for s in steps:
                click(g, s); g.wait_for_timeout(700)
            g.evaluate(scroll); g.wait_for_timeout(700)
            x = g.evaluate(pinned)
            if not x:
                ok(f"폭 {w}: {name}의 제목이 위에 붙음", False); continue
            top = g.evaluate(where, x)[0]
            g.evaluate("x=>{[...document.querySelectorAll('[data-g]')].find(b=>b.dataset.g===x).click();document.getAnimations().forEach(a=>{a.pause();a.currentTime=0})}", x)
            start = g.evaluate(where, x)[0]
            g.evaluate("()=>document.getAnimations().forEach(a=>{try{a.finish()}catch(e){}})"); g.wait_for_timeout(500)
            end, filled = g.evaluate(where, x)
            ok(f"폭 {w}: {name}를 위에 붙은 제목으로 접기", abs(start - top) < 2 and 0 < end < h - 40 and filled, dict(전=top, 시작=start, 끝=end, 채워짐=filled))


def moving(b, url, cards):
    print("[옮겨 가기, 동작 줄이기]")
    random.seed(3)
    x = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    g, bad = view(x, url), []
    click(g, GROUPS + "[1]"); g.wait_for_timeout(450); click(g, "document.querySelector('#out details>summary')"); g.wait_for_timeout(450)
    for _ in range(6):
        k = g.evaluate("r=>{const L=[...document.querySelectorAll('#out details[open] .chips a')],a=L[Math.floor(r*L.length)];a.click();return a.getAttribute('href').slice(1)}", random.random())
        g.wait_for_timeout(800)
        r = g.evaluate("""k=>{const e=document.getElementById(k);if(!e)return null;const y=e.getBoundingClientRect().top-document.getElementById('fil').getBoundingClientRect().bottom;
          return [e.open&&!!e.children[1]&&location.hash==='#'+k,y>=40&&y<=90||scrollY+innerHeight>=document.documentElement.scrollHeight-2]}""", k)
        if r != [True, True]:
            bad.append((k, r))
    ok("성분과 상품 이름을 눌러 옮겨 가기", not bad, bad[:3])
    g.go_back(); g.wait_for_timeout(700)
    ok("뒤로 가기", g.evaluate("!!document.getElementById(decodeURIComponent(location.hash.slice(1)))?.open"))
    # 제목을 누르면 처음 열었을 때와 똑같아야 한다. 보기, 분류, 펼친 소분류와 약, 주소, 조금 내린 화면을 모두 바꿔 놓고 누른다
    look = "[document.getElementById('out').innerHTML,document.getElementById('cnt').textContent,document.getElementById('ch').value,document.querySelector('#tabs [aria-pressed=true]').dataset.k,scrollY,location.hash]"
    h = view(x, url); first = h.evaluate(look)
    click(h, GROUPS + "[1]"); h.wait_for_timeout(450); click(h, "document.querySelector('#out details>summary')"); h.wait_for_timeout(450)
    click(h, "document.querySelector('#out details[open] .chips a')"); h.wait_for_timeout(700); at = h.evaluate("location.hash")
    h.select_option("#ch", "5"); click(h, "document.querySelector('[data-k=prod]')"); h.wait_for_timeout(300); click(h, GROUPS + "[0]"); h.wait_for_timeout(450)
    h.evaluate("scrollTo(0,30)"); h.wait_for_timeout(300); mid = h.evaluate(look); h.touchscreen.tap(130, 6); h.wait_for_timeout(1500)
    last = [v.replace(' class=""', "") if isinstance(v, str) else v for v in h.evaluate(look)]
    ok("제목을 누르면 첫 화면으로 (전체, 모두 접힘, 맨 위)", at and mid[1:5] != first[1:5] and last == first, (mid[1:], last[1:], len(last[0]), len(first[0])))
    h.go_back(); h.wait_for_timeout(700)
    ok("그 뒤 뒤로 가기로 보던 약에 돌아감", h.evaluate("k=>location.hash===k&&!!document.getElementById(decodeURIComponent(k.slice(1)))?.open", at), at)
    h = view(x, url, wait=500); h.click("#mag"); h.wait_for_timeout(500)
    under = h.evaluate("document.elementFromPoint(130,34).id"); h.keyboard.press("Tab"); at = h.evaluate("document.activeElement.id||document.activeElement.dataset.k")
    ok("검색 중에는 숨은 제목이 눌리거나 골라지지 않음", under == "q" and at == "all", (under, at))
    # 화면 전체가 바뀔 때: 넘어가는 중을 멈춰 세워 찍는다. 예전 모습에서 시작해야 하고, 비거나 옅어지는 순간 없이 예전 색과 새 색의 사이로만 지나가야 한다
    h, bad = view(x, url), []
    snap = lambda: base64.b64encode(h.screenshot(clip={"x": 0, "y": 122, "width": 390, "height": 700})).decode()
    for name, js in (("분류", "const e=document.getElementById('ch');e.value='5';e.dispatchEvent(new Event('change',{bubbles:true}))"), ("모두 펼치기", "document.getElementById('tog').click()"),
                     ("이름 누르기", "document.querySelector('#out details[open] .chips a').click()"), ("뒤로 가기", "history.back()"), ("한약", "document.querySelector('[data-k=herb]').click()"), ("제목", "scrollTo(0,0);document.getElementById('home').click()")):
        if name == "제목":
            h.evaluate("scrollTo(0,0)"); h.wait_for_timeout(300)
        L = [snap()]
        if not h.evaluate("""js=>new Promise(r=>{let n=99;new Function(js)();(function f(){window.M=document.getAnimations().find(a=>a.effect.target?.classList.contains('old'));M?(M.pause(),r(1)):n--?setTimeout(f,5):r(0)})()})""", js):
            bad.append((name, "덮은 모습이 없음")); continue
        h.evaluate("M.currentTime=0"); h.wait_for_timeout(400)  # 화살표가 다 돌 때까지
        for t in (0, 60, 130, 220):
            h.evaluate("t=>{M.currentTime=t}", t); L.append(snap())
        h.evaluate("M.finish()"); h.wait_for_timeout(250); L.append(snap())
        r = h.evaluate(BLEND, L) + [h.evaluate("document.querySelectorAll('.old').length")]
        if r[0] > 60 or r[1] > 60 or r[2] or L[0] == L[-1]:
            bad.append((name, r))
    ok("화면 전체가 바뀔 때 깜박이지 않고 예전 모습에서 새 모습으로 넘어감", not bad, bad)
    k = [i for i, (p, _) in cards.items() if p == "ing"][200]
    g = view(x, url + "#" + k)
    ok("약 주소로 바로 열기", g.evaluate("k=>!!document.getElementById(k)?.open", k), k)
    g = view(b, url, reduced_motion="reduce", wait=500)
    click(g, GROUPS + "[1]"); a = g.evaluate("[document.querySelectorAll('#out details').length>0,document.getAnimations().length]")
    click(g, GROUPS + "[1]"); z = g.evaluate("[document.querySelectorAll('#out details').length," + LEFT + "]")
    click(g, "document.getElementById('tog')"); z += g.evaluate("[document.getAnimations().length,document.querySelectorAll('.old').length]")
    ok("'동작 줄이기'에서는 움직임 없이 바로 바뀜", a == [True, 0] and z == [0, 0, 0, 0], (a, z))


def offlabel(b, url, cards):
    """내용이 아직 없어도 시험할 수 있게 시험용 내용을 끼워 넣어 본다"""
    print("[오프라벨]")
    pick = {k: next(i for i, (p, x) in cards.items() if p == k and x.get("src")) for k in ("prod", "ing", "herb")}
    test = [{"id": i, "name": "", "use": "시험용도가나다", "how": "시험", "note": "", "src": [["시험", "https://example.com/"]], "ok": "2026-01-01"} for i in pick.values()]

    def page(rows, w=390, at=""):
        x = b.new_context(viewport={"width": w, "height": 844}, has_touch=w < 900, service_workers="block")
        x.route("**/offlabel.json*", lambda r: r.fulfill(json=rows))
        return view(x, url + at, w)

    ok("내용이 하나도 없으면 단추도 없음", page([]).evaluate("document.getElementById('off').hidden"))
    seen = "()=>[...document.querySelectorAll('.ofb')].filter(e=>e.getBoundingClientRect().height>0).length"
    bad = []
    for k, i in pick.items():
        g = page(test, at="#" + i)
        a = g.evaluate(seen); click(g, "document.getElementById('off')"); g.wait_for_timeout(300)
        z = g.evaluate(seen), g.evaluate("i=>(e=>e.className==='ofb'&&!!e.querySelector('.ofl')&&!!e.querySelector('.src a'))(document.getElementById(i).children[1].lastElementChild)", i)
        click(g, "document.getElementById('off')"); g.wait_for_timeout(300)
        if (a, z, g.evaluate(seen)) != (0, (1, True), 0):
            bad.append((k, a, z))
    ok("처음에는 안 보이고, 누르면 카드 맨 끝에 표시와 근거까지 나오고, 다시 누르면 사라짐 (상품, 성분, 한약)", not bad, bad)
    g = page(test, 1180)
    g.fill("#q", "시험용도가나다"); g.wait_for_timeout(400); a = g.inner_text("#cnt")
    click(g, "document.getElementById('off')"); g.wait_for_timeout(400)
    ok("켰을 때만 오프라벨 내용이 검색됨", (a, g.inner_text("#cnt")) == ("검색 결과 0개", "검색 결과 3개"), (a, g.inner_text("#cnt")))
    bad = []
    for w in (320, 390, 820, 1180):
        g = page(test, w)
        r = g.evaluate("(()=>{const o=document.getElementById('off').getBoundingClientRect(),h=document.querySelector('h1').getBoundingClientRect();return [" + SPILL + ",o.left-h.right,innerWidth-o.right]})()")
        g.click("#mag"); g.wait_for_timeout(500)
        cover = g.evaluate("(o=>getComputedStyle(o).visibility==='visible'&&o.getBoundingClientRect().left<document.querySelector('.pill').getBoundingClientRect().right)(document.getElementById('off'))")
        if r[0] > 0 or r[1] < 0 or r[2] < 0 or cover:
            bad.append((w, r, cover))
    ok("단추가 제목이나 늘어난 검색창과 겹치지 않음", not bad, bad)


def offline(b, cards):
    print("[휴대폰 저장과 업데이트]")
    keep = [f for f in ROOT.iterdir() if f.is_file() and not f.name.startswith(".")]
    put = lambda d: [shutil.copy(f, d / f.name) for f in keep]
    with tempfile.TemporaryDirectory() as t:
        site = Path(t)
        put(site)  # 예전 버전인 척하는 사이트
        (site / "index.html").write_text((site / "index.html").read_text("utf-8").replace("<title>", '<meta name="old" content="1"><title>', 1), "utf-8")
        (site / "sw.js").write_text(re.sub(r'const V="note-\w+"', 'const V="note-00000000"', (site / "sw.js").read_text("utf-8")), "utf-8")
        url, s = serve(site)
        x = b.new_context(viewport={"width": 390, "height": 844})
        old = lambda g: g.evaluate("!!document.querySelector('meta[name=old]')")
        g = view(x, url, wait=300); g.evaluate("navigator.serviceWorker.ready.then(()=>1)"); g.wait_for_timeout(1200); first = old(g); g.close()
        put(site)
        seen = []
        for _ in range(3):
            g = view(x, url, wait=1500); seen.append(old(g)); g.close()
        ok("새 버전을 올리면 두세 번 안에 새 화면이 나옴", first and not seen[-1], (first, seen))
        s.shutdown(); s.server_close()
        g = view(x, url)
        g.fill("#q", "타이레놀"); g.wait_for_timeout(500)
        ok("인터넷이 없어도 열리고 찾아짐", "결과" in g.inner_text("#cnt") and g.evaluate("[400,500,700].every(w=>document.fonts.check(w+' 16px \"OTC Note Sans\"'))"), g.inner_text("#cnt"))
        ok("예전 저장본은 지워짐", len(g.evaluate("caches.keys()")) == 1, g.evaluate("caches.keys()"))


# ---------------------------------------------------------------- --all
def doses(b, url):
    print("[모든 용법 표]")
    for w in (360, 390):
        g = view(b, url, w)
        click(g, "document.querySelector('[data-k=prod]')"); g.wait_for_timeout(300); click(g, "document.getElementById('tog')"); g.wait_for_timeout(600)
        for _ in range(40):
            g.evaluate(TO_END)
            if not g.evaluate("(m=>{if(m)m.click();return !!m})(document.querySelector('.more:not([hidden])'))"):
                break
        n, clip = g.evaluate("document.querySelectorAll('.dose').length"), g.evaluate(CLIPPED)
        ok(f"폭 {w}: 용법 표 {n}개가 잘리지 않음", n > 500 and not clip, clip[:5])


WRONG = """()=>{const E=[],o=document.getElementById('out'),Q=(s,r=document)=>[...r.querySelectorAll(s)];
 for(const c of ['mv','go','end','shut','off'])if(Q('#out .'+c).length)E.push('남은 표시 '+c);
 if(Q('#out [style]').some(e=>e.getAttribute('style')))E.push('남은 style');
 for(const g of Q('.grp',o)){const b=g.querySelector('[data-g]');if(!b)continue;const on=b.getAttribute('aria-expanded')==='true',n=g.querySelector('.gi')?.children.length||0,t=+b.querySelector('span').textContent;
  if(on!==g.classList.contains('on')||on!==g.querySelector('h5').classList.contains('sk')||on!==n>0)E.push('소분류 상태 어긋남 '+b.textContent);
  const last=!g.nextElementSibling?.matches('.grp');if(on&&n!==t&&!(last&&(g.getBoundingClientRect().bottom>innerHeight*3||Q('.more:not([hidden])',g.parentElement).length)))E.push('카드 수 다름 '+b.textContent+' '+n)}
 for(const d of Q('details',o))if(d.open&&d.children.length<2)E.push('빈 카드 '+d.id);
 const I=Q('details[id]',o).map(e=>e.id);if(new Set(I).size!==I.length)E.push('같은 카드 두 번');
 const h=document.getElementById('hd').classList,st=scrollY>=56,ty=document.activeElement.id==='q';
 if(h.contains('stuck')!==st||h.contains('typing')!==ty||h.contains('nav')!==(st&&!ty)||h.contains('open')!==(ty||!!document.getElementById('q').value))E.push('위쪽 줄 상태 어긋남 '+h);
 if(Q('*').filter(e=>getComputedStyle(e).backdropFilter!=='none').length>5)E.push('흐림이 너무 많음');
 if(document.documentElement.scrollWidth>innerWidth)E.push('옆으로 넘침');return E}"""
PLACES = """()=>{const y0=document.getElementById('fil').getBoundingClientRect().bottom,R={},C=[...document.querySelectorAll('#out>div')];
 for(const e of document.querySelectorAll('#hd,#top,#out h2,#out h5 button,#out details[id]>summary,#out .more:not([hidden])')){const r=e.getBoundingClientRect();if(e.closest('.off>.gb')||e.closest('.shut>:not(summary)'))continue;
  const n=(e.tagName==='SUMMARY'?'s:'+e.parentElement.id:e.tagName+':'+(e.id||e.dataset.g||(e.matches('.more')?'more '+e.parentElement.querySelector('h2').textContent:e.textContent.slice(0,24))))+'|'+C.indexOf(e.closest('#out>div'));
  if(e.id==='hd'||r.bottom>y0+1&&r.top<innerHeight-1)R[n]=r.top}return R}"""


def wander(b, url, seeds, steps=80):
    """아무거나 눌러 보며 상태가 어긋나거나 화면이 튀는지 본다"""
    print("[무작위 조작]")
    for seed in seeds:
        random.seed(seed)
        for w, h in ((390, 844), (1180, 800), (820, 1100)):
            g, wrong, jumps, n = view(b, url, w, h), [], [], 0
            seen = "(e=>{const r=e.getBoundingClientRect();return r.top>document.getElementById('fil').getBoundingClientRect().bottom-4&&r.bottom<innerHeight+30})"
            pick = lambda s: g.evaluate(f"([s,x])=>{{const A=[...document.querySelectorAll(s)],L=A.filter({seen});return L.length?A.indexOf(L[Math.floor(x*L.length)]):-1}}", [s, random.random()])
            for step in range(steps):
                op = random.choices(["group", "card", "full", "kind", "ch", "fold", "tog", "search", "clear", "scroll", "more", "link"], [34, 22, 5, 3, 3, 1, 1.5, 3, 3, 16, 2, 3])[0]
                sel = {"group": "#out [data-g]", "card": "#out details[id]>summary", "full": "#out .full>summary", "more": "#out .more:not([hidden])", "link": "#out .chips a"}.get(op)
                if sel:
                    still = op in ("group", "card", "full") and random.random() < .5
                    if still:
                        g.wait_for_timeout(450)
                    i = pick(sel)
                    if i < 0:
                        continue
                    if not still:
                        g.evaluate("([s,i])=>document.querySelectorAll(s)[i].click()", [sel, i])
                    else:  # 움직임을 멈춰 놓고 누르기 직전과 직후, 끝나기 직전과 직후의 자리를 견준다
                        y, A = g.evaluate("scrollY"), g.evaluate(PLACES)
                        g.evaluate("([s,i])=>{document.querySelectorAll(s)[i].click();document.getAnimations().forEach(a=>{a.pause();a.currentTime=0})}", [sel, i]); B = g.evaluate(PLACES)
                        g.evaluate("()=>document.getAnimations().forEach(a=>{a.currentTime=a.effect.getComputedTiming().endTime-.01})"); C = g.evaluate(PLACES)
                        g.evaluate("()=>document.getAnimations().forEach(a=>{try{a.finish()}catch(e){}})"); g.wait_for_timeout(120); D = g.evaluate(PLACES); n += 1
                        far = w >= 900 and abs(g.evaluate("scrollY") - y) > h / 2  # 두 칸에서 멀리 옮겨질 때 반대쪽 칸은 옅게 바뀐다(정한 동작)
                        jump = [k for k in A if k in B and abs(A[k] - B[k]) > 1.6] + [k for k in D if k in C and abs(C[k] - D[k]) > 1.6] + [k for k in D if k not in C and D[k] < h - 60]
                        jump += [] if far else [k for k in A if k not in B and A[k] < h - 60 and k[:2] != "s:"]
                        jumps += [(step, op, jump[:2])] if jump else []
                elif op == "kind":
                    click(g, f"document.querySelector('[data-k={random.choice(['all', 'all', 'ing', 'prod', 'herb'])}]')")
                elif op == "ch":
                    g.select_option("#ch", random.choice(["", "", "1", "7", "13", "32", "38", "40"]))
                elif op in ("fold", "tog"):
                    click(g, f"document.getElementById('{op}')")
                elif op == "search":
                    g.evaluate("t=>{const e=document.getElementById('q');e.focus({preventScroll:true});e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}", random.choice(["비타민", "ㅂ", "a", "타이레놀", "없는이름", "가스 설사"]))
                    g.wait_for_timeout(60)
                    if random.random() < .7:
                        g.evaluate("document.getElementById('q').blur()")
                elif op == "clear":
                    g.evaluate("()=>{if(document.getElementById('hd').classList.contains('open'))document.getElementById('mag').click()}")
                else:
                    g.evaluate("y=>scrollBy(0,y)", random.choice([-3000, -600, -200, 150, 400, 900, 2500, 99999]))
                g.wait_for_timeout(random.choice([0, 20, 60, 110, 180, 260, 500]))
                if random.random() < .45:
                    g.wait_for_timeout(700)
                    e = g.evaluate(WRONG)
                    wrong += [(step, op, e[:2])] if e else []
            ok(f"씨앗 {seed}, 폭 {w}: {steps}번 조작, 튐 검사 {n}번", not wrong and not jumps, (wrong[:3], jumps[:3]))
            g.context.close()


# ---------------------------------------------------------------- --speed, --shot
def speed(b, url, slow=6):
    print(f"[속도] CPU를 {slow}배 느리게. 응답: 누른 뒤 화면이 바뀌기까지, 멈춤: 그 뒤 0.9초 안에 화면이 가장 오래 멈춘 시간. 세 번 가운데 값(ms)")
    acts = [("검색 열기", "document.getElementById('mag').click()"), ("검색 닫기", "document.getElementById('mag').click()"), ("소분류 펼침", GROUPS + "[1].click()"),
            ("약 펼침", "document.querySelector('#out details>summary').click()"), ("약 접음", "document.querySelector('#out details>summary').click()"), ("상품으로", "document.querySelector('[data-k=prod]').click()"),
            ("전체로", "document.querySelector('[data-k=all]').click()"), ("모두 펼치기", "document.getElementById('tog').click()"), ("펼친 채 스크롤", "(async()=>{for(let i=0;i<50;i++){scrollBy(0,60);await new Promise(requestAnimationFrame)}})()"),
            ("모두 접기", "scrollTo(0,0);document.getElementById('fold').click()"), ("한 글자 검색", "const e=document.getElementById('q');e.value='a';e.dispatchEvent(new Event('input',{bubbles:true}))")]
    seen = {n: [] for n, _ in acts}
    for _ in range(3):
        g = view(b, url, is_mobile=True, device_scale_factor=3)
        g.context.new_cdp_session(g).send("Emulation.setCPUThrottlingRate", {"rate": slow})
        g.wait_for_timeout(1500)
        for name, js in acts:
            seen[name].append(g.evaluate("async()=>{const t=performance.now();" + js + ";document.body.offsetHeight;const a=performance.now()-t;let m=0,l=performance.now();while(l-t<900){await new Promise(requestAnimationFrame);const n=performance.now();m=Math.max(m,n-l);l=n}return [a,m]}"))
            g.wait_for_timeout(300)
        g.context.close()
    mid = lambda L: round(sorted(L)[1])
    for name, r in seen.items():
        print(f"        {name:<10} 응답 {mid([a for a, _ in r]):>4}   멈춤 {mid([m for _, m in r]):>4}")


def shots(b, url):
    out = Path(tempfile.gettempdir()) / "otcnote-shots"
    out.mkdir(exist_ok=True)
    for w, h, dark in ((390, 844, 0), (390, 844, 1), (320, 640, 0), (820, 1100, 0), (1180, 800, 0)):
        g = view(b, url, w, h, color_scheme="dark" if dark else "light", device_scale_factor=2)
        name = f"{w}{'-dark' if dark else ''}"
        g.screenshot(path=out / f"{name}-1-first.png")
        click(g, GROUPS + "[1]"); g.wait_for_timeout(500); click(g, "document.querySelector('#out details>summary')"); g.wait_for_timeout(500)
        g.screenshot(path=out / f"{name}-2-open.png")
        g.evaluate("scrollTo(0,500)"); g.wait_for_timeout(500); g.screenshot(path=out / f"{name}-3-scrolled.png")
        g.evaluate("scrollTo(0,0)"); g.wait_for_timeout(400); g.click("#mag"); g.wait_for_timeout(500); g.keyboard.type("비타민", delay=30); g.wait_for_timeout(600)
        g.screenshot(path=out / f"{name}-4-search.png")
    print("찍은 곳:", out)


def main():
    has = lambda a: a in sys.argv
    data, cards = files()
    if not has("--files"):
        from playwright.sync_api import sync_playwright
        url, _ = serve(ROOT)
        with sync_playwright() as p:
            b = launch(p)
            if has("--speed"):
                speed(b, url)
            elif has("--shot"):
                shots(b, url)
            else:
                first_screen(b, url, cards)
                widths(b, url, data, has("--all"))
                search(b, url, cards)
                folding(b, url)
                moving(b, url, cards)
                offlabel(b, url, cards)
                offline(b, cards)
                if has("--all"):
                    doses(b, url)
                    wander(b, url, (1, 2))
                ok("스크립트 오류 없음", not ERRORS, ERRORS[:3])
            b.close()
    print("\n모두 통과" if not FAILED else f"\n실패 {len(FAILED)}개: " + " / ".join(FAILED))
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())

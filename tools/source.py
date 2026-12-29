"""약학정보원 원문을 내려받아 카드의 문장과 견준다. 저장소 어디서 실행해도 된다.

    python3 tools/source.py --get            노트가 가리키는 원문을 모두 내려받음 (저장소 옆 otc-source 폴더. 이미 있는 것은 건너뜀)
    python3 tools/source.py --diff [이름 …]   원문에서 찾지 못한 말이 있거나 이름이 약학정보원과 다른 카드를 보여 줌. 이름을 적으면 그 약만
    python3 tools/source.py --show 이름       카드와 원문(성분, 효능, 용법, 주의사항, 복약정보)을 함께 봄
    python3 tools/source.py --find [이름 …]   약학정보원에서 이름으로 찾아 제품명, 성분, 회사, 주소를 보여 줌 (크롬 필요). 이름이 없으면 출처를 못 찾은 것 모두
    python3 tools/source.py --ing            상품 원문에 걸린 성분 주소를 모아 성분정보를 내려받고, 약리기전이 없거나 책에서 채운 성분의 약효분류와 작용기전을 보여 줌
    python3 tools/source.py --from [이름 …]   정보마다 어디에서 가져왔는지 보여 줌. 이름이 없으면 전체 개수와, 책의 쪽을 적어 두지 않은 자리 (인터넷 없이 됨)
    python3 tools/source.py --book [이름 …]   책에서 채운 약리기전과, 책의 몇 쪽에서 무슨 말을 찾으면 되는지 보여 줌 (인터넷 없이 됨)
    python3 tools/source.py --done 이름 …     문장마다 대조를 마친 약에 오늘 날짜(ok)를 적음

--diff 는 사람이 읽을 곳을 좁혀 줄 뿐이다. 걸린 것은 원문을 읽고 고치거나 지우고, 걸리지 않아도 뜻이 같은지는 읽어야 안다.
영어 용어와 원문 한글의 짝은 tools/terms.txt 에 있다. 맞는 말인데 걸리면 짝을 더한다.
www.health.kr 에 접속할 수 있는 곳에서만 된다. 내려받은 원문은 저작권이 있으니 저장소에 올리지 않는다.
"""
import datetime, difflib, html.parser, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(errors="replace")
SITE = os.environ.get("KPIC", "https://www.health.kr")
OUT = Path(os.environ.get("OTC_SOURCE", ROOT.parent / "otc-source"))
HEADS = ["성분 / 함량", "첨가제", "KPIC 약효분류", "도핑금지 약물정보", "효능 · 효과", "용법 · 용량", "사용상의 주의사항", "복약정보", "제조 · 수입사", "법적 고지"]
_page = None


# ---------------------------------------------------------------- 원문 읽기
class Text(html.parser.HTMLParser):
    """화면 글을 줄마다 나눈다. 성분 이름에 걸린 주소는 «I000039»처럼 뒤에 붙인다"""
    BLOCK = {"p", "div", "li", "ul", "ol", "tr", "td", "th", "dt", "dd", "dl", "section", "article", "main", "header", "footer", "nav", "button", "br", "table", "h1", "h2", "h3", "h4", "h5", "h6", "label", "option"}
    CELL = re.compile(r"labelCell|valueCell|groupTitle|pathChip|pathStep|pathSep")  # 표의 칸 이름, 값, 약효분류의 단계
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}

    def __init__(self):
        super().__init__()
        self.lines, self.now, self.skip, self.code = [], "", 0, ""

    def cut(self):
        t = re.sub(r"\s+", " ", self.now).strip()
        if t:
            self.lines.append(t)
        self.now = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK or self.CELL.search(kind := dict(attrs).get("class") or ""):
            self.cut()
        elif re.search(r"__amt\b", kind):  # 성분 이름과 함량 사이
            self.now += " | "
        if tag == "a":
            m = re.search(r"/drug-info/ingredient(?:\?code=|/)([\w-]+)", dict(attrs).get("href") or "")
            self.code = m[1] if m else ""

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.cut()

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.cut()
        elif tag == "a" and self.code:
            self.now, self.code = self.now + f" «{self.code}» ", ""

    def handle_data(self, d):
        if not self.skip:
            self.now += d


def lines(page):
    t = Text()
    t.feed(page)
    t.cut()
    return t.lines


def browser():
    global _page
    if not _page:
        from playwright.sync_api import sync_playwright
        import check
        _page = check.launch(sync_playwright().start(), out="127.0.0.1" not in SITE).new_page()
    return _page


def fetch(url, need):
    """글이 바로 오면 그대로, 화면이 뜬 뒤에 채워지는 쪽이면 크롬으로 연다"""
    ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36", "Accept-Language": "ko"})
    for again in 3, 8, 0:
        try:
            got = lines(urllib.request.urlopen(ask, timeout=40).read().decode("utf-8", "replace"))
            if need in got:
                return got
            break
        except OSError as e:  # 막힘, 시간 초과, 끊김
            if "403" in str(e):
                raise SystemExit(f"{url}\n접속이 막혀 있음(403). 환경 설정의 허용 도메인에 www.health.kr 이 있는지 볼 것. 있는데도 막히면 사이트가 막은 것이니 돌아가지 말고 주인에게 알릴 것")
            time.sleep(again)
    g = browser()
    g.goto(url, wait_until="networkidle")
    return lines(g.content())


def keep(url, path, need):
    if path.exists():
        return True
    got = fetch(url, need)
    if need not in got:
        print("  글을 찾지 못함:", url)
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(url + "\n" + "\n".join(got) + "\n", "utf-8")
    time.sleep(0.7)  # 남의 사이트이므로 천천히
    return True


def parts(text):
    """제목이 마지막으로 나온 곳부터 다음 제목까지 (앞에 나오는 것은 단추)"""
    ls = text.split("\n")
    at = sorted((max(i for i, l in enumerate(ls) if l == h), h) for h in HEADS if h in ls)
    return {h: "\n".join(ls[i + 1:at[k + 1][0] if k + 1 < len(at) else len(ls)]) for k, (i, h) in enumerate(at)}


# ---------------------------------------------------------------- 노트
def note():
    data = json.loads((ROOT / "drugs.json").read_text("utf-8"))
    cards = {x["id"]: (kind, c["no"], c["title"], x) for c in data for kind in ("prod", "herb", "ing") for x in c[kind] if set(x) - {"id", "g", "p", "by"}}
    return data, cards


def save(data):
    """한 줄에 분류 하나. 고친 줄만 달라진다"""
    (ROOT / "drugs.json").open("w", encoding="utf-8", newline="\n").write("[\n" + ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in data) + "\n]\n")


code = lambda x: x["src"].rstrip("/").split("/")[-1]
saved = lambda x: OUT / "drug" / (code(x) + ".txt")


def named(cards, names):
    if not names:
        return [c for c in cards.values() if c[0] != "ing" and c[3].get("src")]
    got = [c for c in cards.values() if c[0] != "ing" and any(n in c[3]["ko"] for n in names)]
    return got or sys.exit("노트에 그런 이름이 없음")


# ---------------------------------------------------------------- 견주기
def norm(s):
    for a, b in ("½", " 1/2"), ("⅓", " 1/3"), ("⅔", " 2/3"), ("¼", " 1/4"), ("¾", " 3/4"):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKC", s).lower().replace("μ", "u").replace("µ", "u").replace("㎍", "ug")
    s = re.sub(r"[~∼～–−]", "-", s)
    return re.sub(r"(?<=\d),(?=\d{3})", "", s)


flat = lambda s: re.sub(r"[\sㆍ·・･•]", "", norm(s))
TERMS = sorted(((norm(k.strip()), [flat(v) for v in vs.split("|")]) for k, _, vs in (l.partition("=") for l in (ROOT / "tools/terms.txt").read_text("utf-8").splitlines() if "=" in l and l[0] != "#")), key=lambda t: -len(t[0]))
UNIT = {"t": "정", "c": "캡슐|캅셀|캡셀|캅슐", "포": "포", "병": "병", "매": "매|장", "회": "회|번", "번": "회|번", "개": "개", "환": "환", "방울": "방울|점안",
        "세": "세", "개월": "개월|달", "주": "주", "일": "일", "시간": "시간", "h": "시간", "분": "분", "초": "초", "년": "년", "달": "개월|달", "주간": "주",
        "mg": "mg|밀리그램", "g": "g|그람|그램", "ug": "ug|mcg|마이크로그", "ml": "ml|cc|밀리리터", "iu": "iu|i\\.u|아이유|국제단위|단위", "단위": "단위", "cm": "cm|센티", "mm": "mm", "%": "%|퍼센트", "℃": "℃|도|°c", "도": "℃|도|°c", "w/v": ""}
NUM = re.compile(r"(\d+(?:\.\d+)?(?:/\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?(?:/\d+)?))?\s*(mg|ml|ug|iu|cm|mm|kg|g|개월|시간|주간|방울|단위|[tch](?![a-z])|[포병매회번개환세주일분초년달도%℃])?")
SAME = {("1", "세"): [("12", "개월")], ("2", "세"): [("24", "개월")], ("1", "주"): [("7", "일"), ("일", "주일")], ("2", "주"): [("14", "일")], ("1", "회"): [("한", "번")], ("4", "주"): [("1", "개월")]}
SKIP = set("dur 임부금기 등급 노인주의 연령금기 용량주의 병용금기 분할주의 하루 1회 이상 이하 미만 초과 최대 처음 이후 먹기 쓰기 바르기 먼저 상담 중단 바로 그대로면 그대로 금지 복용 사용 먹는 먹으면 먹어도 써도 쓰는 함께 없이 계속 오래 많이 조금 정도 간격 주의 확인 병원 약사 의사 위험 가능 있음 없음 있을 있으면 있는 때 것 등 및 또는 특히 모두 각각 성분 과민 함유 병력 치료 질환 환자 사람 부위 다른 같은 생기면 심하면 나타나면 약은 성인 어른 여성 남성 임신부 수유부 정상 관련 원래 따로 심한 나눠 나눠서 나머지 안에 안으로 괜찮음 바르는 약도 식사 변이 이유 방해 필요 필요하면 처음엔 다음 그날 넘게 넘으면 전에 뒤에 동안 때만 만큼".split())
END = re.compile(r"(?:으로|에서|하면|하기|이면|으면|에게|부터|까지|마다|에는|이나|거나|지만|하는|되는|된|한|만|을|를|이|가|은|는|의|과|와|로|에|도|고|면)$")


def missing(phrase, src):
    """원문에 없는 말. 앞은 숫자와 용어(거의 확실), 뒤는 한글 낱말(말투가 달라 그럴 수 있음)"""
    t, sure, maybe, hit, words = norm(phrase), [], [], 0, 0
    for m in NUM.finditer(t):
        a, b, u = m.groups()
        for v in filter(None, (a, b)):
            near = [(str(int(v) + 1), "세미만")] if u == "세" and v.isdigit() else []  # '만 15세 미만'은 14세까지
            for n, w in [(v, u)] + SAME.get((v, u), []) + near:
                if re.search(rf"(?<![\d.]){re.escape(n)}(?!\d)" + (rf"[^\n]{{0,14}}?(?:{UNIT.get(w, re.escape(w))})" if w else ""), src):
                    hit += 1
                    break
            else:
                sure.append(v + (u or ""))
    t = NUM.sub(" ", t)
    for k, alts in TERMS:
        if k not in t:  # 정규식은 느려서 글자가 있을 때만 씀
            continue
        found = re.search((r"(?<![a-z])" + re.escape(k) + r"(?![a-z])") if k[0].isascii() else re.escape(k), t)
        if found:
            if any(a and a in src for a in alts + [flat(k)]):
                hit += 1
            else:
                (sure if k[0].isascii() else maybe).append(k)
            t = t[:found.start()] + " " + t[found.end():]
    for w in re.findall(r"[a-z][a-z'-]+", t):
        if w not in SKIP:
            hit, _ = (hit + 1, 0) if w in src else (hit, sure.append(w))
    for w in re.findall(r"[가-힣]{2,}", t):
        s = END.sub("", w) if len(w) > 2 else w
        if w in SKIP or s in SKIP or len(s) < 2:
            continue
        words += 1
        if not (s in src or len(s) > 2 and s[:2] in src):
            maybe.append(w)
    return sure, maybe if len(maybe) * 2 >= words + hit else []


def claims(kind, x):
    """카드에서 원문으로 확인할 말들"""
    if kind == "prod":
        yield from (("성분", f"{a[1]}") for a in x["ing"] if a[1])
    else:
        yield from (("구성", v) for v in re.split(r",\s*", x["comp"]) if v)
        yield from (("용도", v) for v in re.split(r",\s*", x["use"]) if v)
    yield from (("용법", f"{d[0]} {d[1]}") for d in x["dose"])
    yield from (("대상", v) for v in x.get("age", "").split(" · ") if v)
    yield from (("덧붙임", v) for v in re.split(r"(?<=[^\d])\.\s+|\s·\s", x.get("dn", "")) if v)
    yield from (("복약지도", " ".join(filter(None, s[1:3]))) for s in x["say"])
    for k in x["key"] + x.get("warn", []):
        yield from ((k[0], v) for v in re.split(r",\s*(?![^()]*\))|\s·\s|\.\s+|:\s", k[1]) if v.strip())


def renamed(name, text):
    """약학정보원의 제품 이름이 카드와 다르면 그 이름. 뒤에 함량이나 노즐만 더 붙은 것은 같은 이름으로 본다"""
    real = next((l.strip() for l in text.partition("의약품 상세정보\n")[2].split("\n") if l.strip()), "")
    a, b = (re.sub(r"\([^()]*\)|[\s·]", "", s).lower() for s in (name, real))
    return "" if b.startswith(a) and re.fullmatch(r"(\d.*|.*노즐)?", b[len(a):]) else real


def diff(names):
    _, cards = note()
    got = lost = bad = 0
    for kind, no, title, x in named(cards, names):
        if not x.get("src") or not saved(x).exists():
            lost += 1
            continue
        got += 1
        text = saved(x).read_text("utf-8")
        src, seen, out = flat(text), set(), []
        if real := renamed(x["ko"] if kind == "prod" else x["ref"], text):
            out.append(f"     이름 | {x['ko'] if kind == 'prod' else x['ref']}  <- 약학정보원에는 {real}")
        for where, v in claims(kind, x):
            sure, maybe = missing(v, src)
            if (sure or maybe) and (where, v) not in seen:
                seen.add((where, v))
                out.append(f"     {where} | {v}  <- {', '.join(sure)}{'  ? ' + ', '.join(maybe) if maybe else ''}")
        if out:
            bad += 1
            print(f"\n[{no} {title}] {x['ko']}  {x['src']}{'  (대조함 ' + x['ok'] + ')' if x.get('ok') else ''}\n" + "\n".join(out))
    for kind, no, title, x in (c for c in cards.values() if c[0] == "ing" and not names):
        for s in x["say"]:
            p = cards[s[3]][3]
            if saved(p).exists() and (m := missing(f"{s[1]} {s[2]}", flat(saved(p).read_text("utf-8"))))[0]:
                print(f"\n[성분] {x['en']} | {s[1]} {s[2]}  <- {', '.join(m[0])}   ({p['ko']})")
        kpic = flat("\n".join(parts(saved(cards[i][3]).read_text("utf-8")).get("KPIC 약효분류", "") for i in x.get("co", []) if saved(cards[i][3]).exists()))
        if kpic and (m := missing(x["cls"], kpic))[0]:
            print(f"\n[성분] {x['en']} | 계열 {x['cls']}  <- {', '.join(m[0])}   ({', '.join(cards[i][3]['ko'] for i in x['co'])}의 KPIC 약효분류)")
    print(f"\n견준 카드 {got}, 원문에 없는 말이 있는 카드 {bad}" + (f", 내려받은 원문이 없는 카드 {lost} (--get 먼저)" if lost else ""))


def show(names):
    _, cards = note()
    for kind, no, title, x in named(cards, names):
        print(f"\n===== [{no} {title}] {x['ko']}  {x.get('src', '출처 없음')}\n" + json.dumps({k: v for k, v in x.items() if k not in ("id", "src", "mf")}, ensure_ascii=False))
        if x.get("src") and saved(x).exists():
            text = saved(x).read_text("utf-8")
            print("\n".join(l for l in text.split("\n") if "취소" in l or "금기" in l and len(l) < 40))
            for h, v in parts(text).items():
                if h not in ("첨가제", "도핑금지 약물정보", "제조 · 수입사", "법적 고지"):
                    print(f"--- {h}\n{v}")


# ---------------------------------------------------------------- 내려받기, 찾기
def get():
    _, cards = note()
    todo = [x for k, *_, x in cards.values() if k != "ing" and x.get("src")]
    for i, x in enumerate(todo):
        keep(SITE + "/drug/" + code(x), saved(x), "사용상의 주의사항")
        if i % 50 == 49:
            print(f"  {i + 1}/{len(todo)}", flush=True)
    print("내려받은 원문", sum(saved(x).exists() for x in todo), "/", len(todo), "->", OUT)


def find(names):
    if not names:
        names = [x["ko"] for k, *_, x in note()[1].values() if k != "ing" and not x.get("src")]
    g = browser()

    def ready(want):
        """목록이 다 그려질 때까지 기다리고 몇 건인지 돌려줌 (이 사이트는 wait_for_function을 막아 둠)"""
        for _ in range(120):
            m = re.search(r"([\d,]+)\s*건", g.evaluate("()=>document.querySelector('main')?.innerText||''"))
            total = int(m[1].replace(",", "")) if m else -1
            if total == 0 or total > 0 and g.evaluate("()=>new Set([...document.querySelectorAll('main a[href^=\"/drug/\"]')].map(a=>a.getAttribute('href'))).size") >= min(total, want) * .9:
                return total
            time.sleep(.25)
        return total

    for n in names:
        g.goto(f"{SITE}/drugs?search_word={urllib.parse.quote(n)}", wait_until="domcontentloaded")
        total = ready(20)
        if total > 20:  # 처음에는 20개만 나온다
            g.evaluate("""()=>{const s=[...document.querySelectorAll('main select')].find(s=>[...s.options].some(o=>o.text.includes('100개')));if(!s)return;const v=[...s.options].find(o=>o.text.includes('100개')).value;Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,v);s.dispatchEvent(new Event('change',{bubbles:true}))}""")
            ready(100)
        rows = g.evaluate("""()=>[...document.querySelectorAll('main a[href^="/drug/"]')].map(a=>{let r=a;for(let i=0;i<6&&!/일반|전문/.test(r.innerText);i++)r=r.parentElement;return [a.getAttribute('href'),r.innerText.replace(/이미지 없음/g,'').trim().replace(/\\s*\\n\\s*/g,' | ')]})""")
        rows = list(dict(reversed(rows)).items())[::-1]  # 한 제품에 주소가 여러 번 걸려 있음
        print(f"\n[{n}] {max(total, len(rows))}개" + (f" 가운데 {len(rows)}개" if total > len(rows) else "") + "".join(f"\n  {SITE}{h}  {t[:200]}" for h, t in rows), flush=True)


def origin(names):
    """목록, 계열, 약리기전, 복약지도, 나머지 내용의 출처. 칸의 뜻은 AGENTS.md의 '출처를 찾는 법'에 있다"""
    data, cards = note()
    extra = json.loads((ROOT / "offlabel.json").read_text("utf-8"))
    spot = [(c["no"], c["title"], kind, x) for c in data for kind in ("prod", "herb", "ing") for x in c[kind]]
    page = lambda i: f"{cards[i][3]['ko']} {cards[i][3]['src']}" if isinstance(i, str) else " ".join(i)  # 노트에 없는 상품은 [이름, 주소]
    listed = lambda x: "책 " + ", ".join(map(str, x["p"])) + "쪽" if "p" in x else "허가사항에 든 성분: " + page(x["by"]) if "by" in x else "책 (쪽을 적어 두지 않음)"
    # 약리기전의 근거는 넷 가운데 하나
    moa = lambda x: "미확인" if not x.get("moa") else "책" if "mb" in x else "상품의 복약정보" if "mo" in x else "상품의 KPIC 약효분류" if "mk" in x else "성분정보의 작용기전"
    if names:
        got = [(i, c) for i, c in cards.items() if any(n.lower() in " ".join([c[3].get("en", ""), c[3]["ko"], c[3].get("alt", "")]).lower() for n in names)]
        for i, (kind, *_, x) in got or sys.exit("노트에 그런 이름이 없음"):
            print(f"\n[{dict(prod='상품', herb='한약', ing='성분')[kind]}] {x.get('en') or x['ko']}")
            rows = [("목록", f"{no} {title}: {listed(y)}") for no, title, _, y in spot if y["id"] == i]
            if kind != "ing":
                rows.append(("내용", f"{x['mf']} {x['src']}" if x.get("src") else "미확인"))
            else:
                rows += [("계열", "상품의 KPIC 약효분류: " + page(m)) for m in x.get("co", [])] or [("계열", "미확인")]
                rows += [("약리기전", f"{moa(x)}: {page(m)}") for m in x.get("mo", x.get("mk", []))] or [("약리기전", moa(x) + (": " + look(x) if "mb" in x else " " + x["src"] if x.get("moa") else ""))]
                rows += [("복약지도", "허가사항: " + page(m)) for m in dict.fromkeys(s[3] for s in x["say"])]
            rows += [("오프라벨", f"{o['use']}: {n} {u}  ({o['ok']} 확인)") for o in extra if o["id"] == i for n, u in o["src"]]
            print("\n".join(f"  {a}  {b}" for a, b in rows))
        return
    count = lambda a: ", ".join(f"{k} {a.count(k)}" for k in dict.fromkeys(a))
    ing = [x for kind, *_, x in cards.values() if kind == "ing"]
    print(f"목록 {len(spot)}곳: {count(['책의 쪽이 있음' if 'p' in x else '허가사항에 든 성분이라 더함' if 'by' in x else '책에서 왔지만 쪽을 적어 두지 않음' for *_, x in spot])}")
    print(f"상품과 한약 {len(cards) - len(ing)}개의 내용: {count(['허가사항' if x.get('src') else '미확인' for kind, *_, x in cards.values() if kind != 'ing'])}")
    print(f"성분 {len(ing)}개의 계열: {count(['상품의 KPIC 약효분류' if x.get('co') else '미확인' for x in ing])}\n성분 {len(ing)}개의 약리기전: {count([moa(x) for x in ing])}\n성분의 복약지도 {sum(len(x['say']) for x in ing)}줄: 모두 그 성분 하나만 든 상품의 허가사항")
    print(f"오프라벨(허가사항 외) {len(extra)}개: 카드 {len({o['id'] for o in extra})}개. 내용과 근거는 offlabel.json")
    print("\n책의 쪽을 적어 두지 않은 자리" + ("" if any(k != "ing" and "p" not in x for *_, k, x in spot) else ": 없음"))
    for kind, name in ("prod", "상품"), ("herb", "한약"):
        for no, title in dict.fromkeys((s[0], s[1]) for s in spot):
            if left := [cards[x["id"]][3]["ko"] for n, _, k, x in spot if n == no and k == kind and "p" not in x]:
                print(f"  {name} {no} {title}: {', '.join(left)}")


look = lambda x: ", ".join(f"{p}쪽 '{w}'" for p, w in x["mb"])  # 책에서 볼 곳


def book(names):
    _, cards = note()
    got = [(no, x) for kind, no, _, x in cards.values() if x.get("mb") and (not names or any(n.lower() in " ".join([x["en"], x["ko"], x.get("alt", "")]).lower() for n in names))]
    for no, x in got:
        print(f"[{no}] {x['en']}{'' if x['en'].startswith(x['ko']) else ' ' + x['ko']}\n     {x['moa']}\n     {look(x)}   {x.get('src', '성분정보 없음')}")
    print(f"\n책에서 채운 약리기전 {len(got)}개. 어느 책인지와 고치는 법은 AGENTS.md의 '책에서 채운 약리기전'에 있다")


def ingredients():
    _, cards = note()
    seen, kpic, single, near = {}, {}, {}, {}  # near: 성분 id → 그 성분이 든 상품 원문에 나온 성분 주소
    for kind, *_, x in cards.values():
        if kind == "ing" or not x.get("src") or not saved(x).exists():
            continue
        p = parts(saved(x).read_text("utf-8"))
        # 한 줄이 "한글 이름 «성분코드» (영어 이름) | 함량"
        rows = [re.match(r"^(.*?)\s*«([\w-]+)»\s*(?:\((.*)\))?\s*$", l.partition(" | ")[0]) for l in p.get("성분 / 함량", "").split("\n")]
        here = [(m[1], m[2], m[3] or "") for m in rows if m]
        for ko, c, en in here:
            seen[c] = (ko.strip(), en.strip())
        for i, _ in x.get("ing", []):
            near.setdefault(i, set()).update(c for _, c, _ in here)
        if kind == "prod" and len(here) == 1 and len(x["ing"]) == 1:
            single[x["ing"][0][0]] = here[0][1]
        name = None
        for l in p.get("KPIC 약효분류", "").split("\n"):  # '성분 / 큰 분류 / › / 작은 분류 …'
            if l == "›":
                continue
            if re.fullmatch(r"[A-Za-z0-9][^가-힣]*", l) and not re.search(r"\($", l):
                name = l
                kpic[name] = []
            elif name:
                kpic[name].append(l)
    key = lambda s: re.sub(r"[^a-z0-9가-힣]", "", s.lower())
    print(f"상품 원문에 나온 성분 {len(seen)}개")
    for i, c in enumerate(seen):
        keep(f"{SITE}/drug-info/ingredient/{c}", OUT / "ing" / (c + ".txt"), "작용기전")
    left = []
    for kind, no, _, x in cards.values():
        if kind != "ing" or x.get("moa") and not x.get("mb"):
            continue
        mine = [key(x["en"])] + [key(w) for w in x["ko"].split() + x.get("alt", "").split()]
        like = {c: max(difflib.SequenceMatcher(None, a, key(b)).ratio() for a in mine for b in seen[c] if b) for c in near.get(x["id"], ())}
        c = x.get("src", "").split("/")[-1] or single.get(x["id"]) or max((c for c in like if like[c] > .55), key=like.get, default="")
        f = OUT / "ing" / (c + ".txt")
        if not c or not f.exists():
            left.append(x["en"])
            continue
        ls = f.read_text("utf-8").split("\n")
        at = [i for i, l in enumerate(ls) if l == "작용기전"]
        stop = next((i for i in range(at[-1] + 1, len(ls)) if ls[i] in ("약동학", "구조식", "동의어", "성분명", "법적 고지", "임부 투여등급")), at[-1] + 8) if at else 0
        ko, en = seen.get(c, ("", ""))
        print(f"\n[{no}] {x['en']}  = {ko} ({en}) {SITE}/drug-info/ingredient/{c}{'' if x['id'] in single or x.get('src') else '   (이름이 비슷한 것. 맞는지 볼 것)'}\n   약효분류: {' > '.join(kpic.get(en, [])) or '-'}\n   작용기전: {' '.join(ls[at[-1] + 1:stop])[:900] if at else '없음'}" + (f"\n   지금은 책에서: {x['moa']}  ({look(x)})" if x.get("mb") else ""))
    if left:
        print("\n짝을 못 찾은 성분:", ", ".join(left))


def done(names):
    data, cards = note()
    day, n = datetime.date.today().isoformat(), 0
    for c in data:
        for part in ("prod", "herb"):
            for x in c[part]:
                if x.get("ko") in names:
                    x["ok"], n = day, n + 1
    save(data)
    print(f"{n}개에 {day}을 적음. 이름은 노트와 똑같이 적어야 한다" + ("" if n == len(names) else f" (못 찾은 것 {len(names) - n}개)"))


if __name__ == "__main__":
    todo = {"--get": lambda a: get(), "--diff": diff, "--show": show, "--find": find, "--ing": lambda a: ingredients(), "--from": origin, "--book": book, "--done": done}
    if len(sys.argv) < 2 or sys.argv[1] not in todo:
        raise SystemExit(__doc__)
    todo[sys.argv[1]](sys.argv[2:])

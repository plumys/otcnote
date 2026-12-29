"""책과 맞추기: 책 PDF를 펴서 노트의 쪽, 책에서 채운 약리기전과 견준다. 책이 올라와 있는 대화에서만 쓴다.

    python3 tools/book.py 책.pdf                   쪽 번호가 맞는지, 눈으로 볼 것, 쪽이 없는 약이 있을 만한 쪽을 분류마다 보여 줌
    python3 tools/book.py 책.pdf 298 299           그 쪽을 그림으로 만들고, 그 쪽에 있어야 할 이름과 약리기전을 보여 줌. --big을 붙이면 위아래로 나눠 크게
    python3 tools/book.py --set 17 베아제정 301     찾은 쪽을 적음 (분류 번호, 이름이나 id, 쪽. 쪽은 여럿도 됨. 적혀 있던 쪽은 바뀜)

쪽은 모두 책에 인쇄된 번호다. PDF가 여러 조각이면 차례대로 모두 적는다.
"글자로 찾음"은 그 쪽의 글자에 이름이 그대로 있다는 뜻이다. 못 찾았다고 없는 것은 아니다. 책의 글자는 인식이 틀린 곳이 많으니 그림을 본다.
그림과 글자는 저장소 옆 otc-source/book 폴더에 둔다. 책은 저작권이 있으니 저장소에 올리지 않는다.
필요한 것: pip install pymupdf
"""
import collections, json, math, os, re, sys, unicodedata
from source import OUT, look as where, note, save

BOOK = OUT / "book"
KIND = {"prod": "상품", "herb": "한약", "ing": "성분"}
FORM = re.compile(r"(연질|장용)?(캡슐|당의정|정|액|시럽|과립|크림|연고|겔|좌제|스프레이)?[\d.]*(mg|%)?$")


# ---------------------------------------------------------------- 책 읽기
def flat(t):
    """띄어쓰기와 기호를 빼고 자모로 푼다. 글자 하나가 잘못 읽혀도 나머지 자모로 찾을 수 있다"""
    return unicodedata.normalize("NFD", re.sub(r"[^0-9a-z가-힣]", "", unicodedata.normalize("NFKC", t).lower()))


def read(files):
    """PDF의 쪽마다 글자. 표의 칸에서 줄이 바뀐 이름도 찾게 두 가지 차례로 읽는다. 한 번 읽은 것은 폴더에 둔다"""
    import pymupdf
    kept, key = BOOK / "text.json", [[os.path.abspath(f), os.path.getsize(f)] for f in files]
    if kept.exists() and (old := json.loads(kept.read_text("utf-8")))["key"] == key:
        return old["text"]
    text = [(flat(p.get_text()) + " " + flat(p.get_text(sort=True))).strip() for f in files for p in pymupdf.open(f)]
    BOOK.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps({"key": key, "text": text}, ensure_ascii=False), "utf-8")
    return text


def names(kind, x):
    """책에서 찾을 이름. alt에는 책에 인쇄된 예전 이름도 있다. 한 글자 이름은 아무 데서나 나오므로 뺀다"""
    got = x["ko"].split() + [re.sub(r" ?\(.*", "", x["en"]), x.get("alt", "")] if kind == "ing" else x["ko"].split(", ") + x.get("alt", "").split()
    return [n for n in map(flat, got) if len(n) > 3]


class Book:
    def __init__(self, files, spots, every):
        self.text, self.every, self.over = read(files), every, {}
        self.gram = [{t[i:i + 3] for i in range(len(t) - 2)} for t in self.text]
        self.seen = collections.Counter(g for page in self.gram for g in page)
        # 인쇄된 번호와 PDF 차례의 차이: 노트의 이름이 제 쪽에서 가장 많이 나오는 값
        hits = {d: sum(self.score(w, q + d) == 1 for *_, w, q in spots) for d in range(-4, 13)} if any(self.text) else {0: 0}
        self.off = max(hits, key=lambda d: (hits[d], -abs(d)))
        self.hits = hits[self.off]

    def has(self, n, i):
        """이름이 글자 그대로 있는지. 더 긴 다른 이름의 일부로만 나온 것(닥터베아제정 속의 베아제정)은 뺀다"""
        t = self.text[i]
        if n not in t:
            return False
        for m in self.over.setdefault(n, [m for m in self.every if n in m and n != m]):
            t = t.replace(m, " ")
        return re.search(n + "(?![\u11a8-\u11ff])", t) is not None

    def score(self, want, i):
        """PDF의 i번째(0부터)에 이름이 있는 정도. 1은 글자 그대로, 나머지는 드문 글자 조각이 겹치는 비율"""
        if not 0 <= i < len(self.text):
            return 0
        if any(self.has(n, i) for n in want):
            return 1
        weigh = lambda g: math.log(len(self.text) / (self.seen[g] + .5))
        part = lambda n: [n[k:k + 3] for k in range(len(n) - 2)]
        return max((round(.99 * sum(weigh(g) for g in part(n) if g in self.gram[i]) / sum(map(weigh, part(n))), 2) for n in want), default=0)

    def at(self, want, q):
        return self.score(want, q + self.off)


def load(files):
    data, cards = note()
    # 자리마다 (분류, 종류, 자리, 카드, 찾을 이름), 쪽이 있으면 쪽마다 하나씩
    spots = [(c, k, x, cards[x["id"]][3], names(k, cards[x["id"]][3])) for c in data for k in KIND for x in c[k]]
    listed = [(*s, q) for s in spots for q in s[2].get("p", [])]
    book = Book(files, listed, {n for *_, w in spots for n in w})
    cures = [(x, q, w) for k, *_, x in cards.values() if k == "ing" for q, w in x.get("mb", [])]
    # 분류의 쪽이 있을 수 있는 범위: 앞 분류의 마지막 표 다음부터 뒤 분류의 첫 표 앞까지
    span = [(c["no"], [q for d, *_, q in listed if d is c]) for c in data]
    room = {no: range((max(span[i - 1][1]) if i else 0) + 1, min(span[i + 1][1]) if i + 1 < len(span) else len(book.text) - book.off) for i, (no, _) in enumerate(span)}
    return data, spots, listed, book, cures, room


def guess(book, kind, card, want, pages):
    """쪽이 없는 약이 있을 만한 쪽. 상품은 제형과 함량을 뺀 이름으로도 찾는다"""
    core = [n for n in [flat(FORM.sub("", card["ko"]))] if kind == "prod" and len(n) > 3]
    got = sorted(((q, max(book.at(want, q), .95 * (book.at(core, q) == 1))) for q in pages), key=lambda g: (-g[1], g[0]))
    return [g for g in got if g[1] >= .6][:6] or [g for g in got[:3] if g[1] >= .35]


def doubt(book, want, q, pages):
    """글자로 못 찾은 이름 뒤에 붙이는 말. 같은 분류에 더 잘 맞는 쪽이 있으면 그 쪽도"""
    n, best = book.at(want, q), max(pages, key=lambda p: book.at(want, p), default=q)
    return f"{n:.2f}" + (f", {best}쪽은 {m:.2f}" if (m := book.at(want, best)) > max(n, .6) else "")


# ---------------------------------------------------------------- 보기
label = lambda x: x.get("en") or x["ko"]


def survey(files):
    data, spots, listed, book, cures, room = load(files)
    if not any(book.text):
        print("이 PDF에는 글자가 없어 기계로 찾을 수 없음. 쪽마다 그림으로 견줄 것. 그림에 인쇄된 번호가 맞는지 먼저 볼 것")
    print(f"PDF {len(book.text)}쪽. 책의 100쪽은 PDF의 {101 + book.off}번째 (노트의 이름과 쪽 {len(listed)}짝 가운데 {book.hits}짝이 제 쪽에서 글자로 찾아짐)")
    bare, todo, eyes = 0, 0, {q for _, q, _ in cures}
    for c in data:
        mine = [s for s in listed if s[0] is c]
        miss = collections.defaultdict(list)
        for _, _, _, x, w, q in mine:
            if book.at(w, q) < 1:
                miss[q].append(f"{label(x)} ({doubt(book, w, q, room[c['no']])})")
        todo += sum(map(len, miss.values()))
        eyes |= set(miss)
        print(f"\n[{c['no']} {c['title']}] 목록이 있는 쪽 {' '.join(map(str, sorted({s[-1] for s in mine})))}")
        for q in sorted(miss):
            print(f"  {q}쪽 눈으로 볼 것: {', '.join(miss[q])}")
        for _, k, spot, x, w in (s for s in spots if s[0] is c and s[1] != "ing" and "p" not in s[2]):
            near, r = guess(book, k, x, w, room[c["no"]]), room[c["no"]]
            print(f"  쪽 없는 {KIND[k]} {x['ko']}: " + (", ".join(f"{q}쪽 {n:.2f}" for q, n in near) or f"못 찾음 ({r.start}-{r.stop - 1}쪽 안에서)"))
            bare += 1
            eyes |= {q for q, _ in near[:1]}
        if also := [f"{label(x)} {'·'.join(map(str, on))}" for d, _, spot, x, w in spots if d is c and "by" in spot and (on := [q for q in sorted({s[-1] for s in mine}) if book.at(w, q) == 1])]:
            print(f"  책의 쪽이 없다고 한 성분인데 표의 쪽에서 글자로 찾아짐: {', '.join(also)}")
    print(f"\n눈으로 볼 이름 {todo}짝, 쪽 없는 약 {bare}곳, 책에서 채운 약리기전 {len({x['id'] for x, *_ in cures})}개({len(cures)}곳)")
    print(f"그림으로 볼 쪽 {len(eyes)}쪽: {' '.join(map(str, sorted(eyes)))}")
    print("찾을 말이 그 쪽의 글자에 없는 약리기전: " + (", ".join(f"{x['en']} {q}쪽 '{w}'" for x, q, w in cures if flat(w) not in (book.text[q + book.off] if 0 <= q + book.off < len(book.text) else "")) or "없음"))


def pages(files, want, big):
    import pymupdf
    data, spots, listed, book, cures, room = load(files)
    leaf = [(d, n) for d in map(pymupdf.open, files) for n in range(len(d))]
    for q in want:
        i = q + book.off
        if not 0 <= i < len(leaf):
            print(f"\n{q}쪽은 이 PDF에 없음")
            continue
        sheet, made = leaf[i][0][leaf[i][1]], []
        box = sheet.rect
        for n, (top, end) in enumerate([(0, .53), (.47, 1)] if big else [(0, 1)]):
            clip = pymupdf.Rect(box.x0, box.y0 + box.height * top, box.x1, box.y0 + box.height * end)
            zoom = 1560 / max(clip.width, clip.height)
            made.append(str(BOOK / f"{q}{'ab'[n] if big else ''}.png"))
            sheet.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip).save(made[-1])
        here = [s for s in listed if s[-1] == q]
        part = [s[0] for s in here] or [c for c in data if q in room[c["no"]]]  # 목록이 없는 쪽이면 그 쪽이 들 수 있는 분류
        title = " / ".join(dict.fromkeys(f"{c['no']} {c['title']}" for c in part))
        print(f"\n{q}쪽 (PDF의 {i + 1}번째) {title}\n  그림  {'  '.join(made)}")
        for k, g in dict.fromkeys((s[1], s[2].get("g", "")) for s in here):  # 상품은 소분류마다
            print(f"  {KIND[k]}{f' [{g}]' if g else ''}  " + ", ".join(label(s[3]) + ("" if book.at(s[4], q) == 1 or not any(book.text) else f" (글자로 못 찾음 {doubt(book, s[4], q, room[s[0]['no']])})") for s in here if (s[1], s[2].get("g", "")) == (k, g)))
        if left := [f"{c['no']} {x['ko']} {g[0][1]:.2f}" for c, k, spot, x, w in spots if k != "ing" and "p" not in spot and q in room[c["no"]] and (g := guess(book, k, x, w, [q])) and g[0][1] >= .6]:
            print(f"  쪽 없는 약 가운데 여기 있을 만한 것  {', '.join(left)}")
        for x, _, w in (m for m in cures if m[1] == q):
            print(f"  약리기전  {x['en']}: {x['moa']}\n      찾을 말 '{w}' {'글자로 찾음' if flat(w) in book.text[i] else '글자로 못 찾음'}. 근거 전체: {where(x)}")


def put(no, name, *to):
    data, cards = note()
    c = next((c for c in data if str(c["no"]) == no), None) or sys.exit("그런 분류 번호가 없음")
    hit = [x for k in KIND for x in c[k] if name in (x["id"], cards[x["id"]][3]["ko"], cards[x["id"]][3].get("en"))]
    if len(hit) != 1 or not to or not all(t.isdigit() for t in to):
        sys.exit(f"{c['no']} {c['title']}에서 '{name}'을 {len(hit)}개 찾음. 이름은 노트와 똑같이(겹치면 id로), 쪽은 숫자로 적는다 {[x['id'] for x in hit]}")
    was = hit[0].pop("p", None) or hit[0].pop("by", None)
    hit[0].pop("by", None)
    row = {**{k: hit[0][k] for k in ("id", "ko", "en", "alt", "g") if k in hit[0]}, "p": sorted(set(map(int, to)))}
    rest = {k: v for k, v in hit[0].items() if k not in row}
    hit[0].clear()
    hit[0].update(row | rest)
    save(data)
    print(f"{c['no']} {c['title']} {name}: {was or '없음'} -> {row['p']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--set"] and len(a) > 3:
        put(*a[1:])
    elif files := [f for f in a if f.lower().endswith(".pdf")]:
        n = [int(t) for t in a if t.isdigit()]
        pages(files, n, "--big" in a) if n else survey(files)
    else:
        raise SystemExit(__doc__)

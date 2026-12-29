"""보관용 zip을 만들고, 지문(SHA-256)을 대조한다.

    python3 tools/backup.py [폴더]              마지막 커밋 그대로 zip을 만듦 (기본: 임시 폴더)
    python3 tools/backup.py --verify 파일.zip   zip이 온전한지, 지금 저장소와 같은지 대조

zip 안: 저장소 파일 전부, 변경 기록 전부(otcnote-history.bundle), PC에서 더블클릭하면 열리는 노트, 파일마다의 지문, 주인이 읽을 설명
기록까지 되살리기: git clone otcnote-history.bundle otcnote
"""
import hashlib, io, json, subprocess, sys, tarfile, tempfile, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sha = lambda b: hashlib.sha256(b).hexdigest()
BUNDLE, SUMS, VIEW = "otcnote-history.bundle", "SHA256SUMS.txt", "OTC note 바로 보기.html"


def git(*a, text=True):
    r = subprocess.run(["git", "-C", str(ROOT), *a], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    return r.decode().strip() if text else r


def committed():
    """마지막 커밋에 들어 있는 파일"""
    with tarfile.open(fileobj=io.BytesIO(git("archive", "HEAD", text=False))) as t:
        return {"otcnote/" + m.name: t.extractfile(m).read() for m in t if m.isfile()}


def view(files):
    """약 정보와 글꼴까지 한 파일에 담은 노트. 서버 없이 더블클릭으로 열린다"""
    import artifact
    with tempfile.TemporaryDirectory() as t:
        for n, b in files.items():
            f = Path(t, n); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)
        artifact.ROOT = Path(t, "otcnote")
        artifact.build(Path(t, "out"))
        page, css, data, more = (Path(t, "out", n).read_bytes().decode() for n in ("index.html", "font.css", "data/drugs.json", "data/offlabel.json"))
    data, more = (json.dumps(json.loads(t), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") for t in (data, more))
    link = '<link rel="stylesheet" href="font.css">'
    assert link in page and "fetch(" in page, "index.html의 모양이 바뀌어 만들 수 없음. 이 함수를 함께 고칠 것"
    return page.replace(link, f"<style>{css}</style>\n<script>const SAVED={data},MORE={more};window.fetch=async u=>({{ok:true,json:async()=>/offlabel/.test(u)?MORE:SAVED}})</script>").encode()


README = """OTC note 백업

만든 날: {day}
담긴 내용: GitHub 저장소 plumys/otcnote 의 {commit} ("{title}")


■ 들어 있는 것

- OTC note 바로 보기.html: 컴퓨터에서 더블클릭하면 인터넷 없이도 열리는 노트입니다. 아이폰과 아이패드에서는 지금처럼 홈 화면의 앱으로 보시면 됩니다.
- otcnote 폴더: 사이트 파일, 약 정보, 글꼴, 아이콘, 안내서(AGENTS.md), 도구. GitHub에 있는 것과 같습니다.
- otcnote-history.bundle: 지금까지의 변경 기록 전부입니다. 직접 여실 일은 없고, GitHub까지 없어졌을 때 기록째 되살리는 용도입니다.
- SHA256SUMS.txt: 파일마다의 지문입니다.

책 PDF는 들어 있지 않으니 따로 보관해 주세요.


■ 다시 시작하는 방법

1. GitHub가 그대로 있을 때
   새 대화나 클로드 코드, 다른 인공지능에 저장소를 연결하고 이렇게 적으시면 됩니다.

   plumys/otcnote 저장소의 AGENTS.md를 끝까지 읽고, 그 규칙대로 이어서 작업해 주세요.

2. GitHub도 없어졌을 때
   이 zip을 인공지능에게 주고 이렇게 적으시면 됩니다.

   otcnote 폴더의 AGENTS.md를 끝까지 읽고, 이 백업으로 GitHub 저장소와 사이트를 되살려 주세요.


■ 지문 확인

지문(SHA-256)은 파일 내용으로 계산한 64글자입니다. 내용이 한 글자만 달라도 지문이 완전히 바뀌기 때문에,
보관한 파일이 손상되거나 바뀌지 않았는지 알 수 있습니다.

- 이 zip의 지문은 함께 받으신 "{zip}.sha256.txt"에 있습니다.
- 윈도우에서 직접 확인: zip이 있는 폴더의 주소창에 cmd 를 치고 Enter, 아래를 붙여 넣으면 지문이 나옵니다.
  certutil -hashfile {zip} SHA256
- 인공지능에게 zip을 주고 "지문을 확인해 주세요"라고 하셔도 됩니다. (도구: tools/backup.py --verify)


■ 참고

otcnote 폴더의 index.html은 더블클릭하면 약 정보가 나오지 않습니다. 고장이 아니라, 브라우저가 내 컴퓨터의
다른 파일을 읽지 못하게 막기 때문입니다. 컴퓨터에서 보실 때는 "OTC note 바로 보기.html"을 여세요.
"""


def make(folder):
    if git("status", "--porcelain"):
        print("주의: 아직 커밋하지 않은 것이 있음. zip에는 마지막 커밋까지만 들어감")
    now = datetime.now(timezone(timedelta(hours=9)))
    top = f"otcnote-backup-{now:%Y%m%d}"
    files = committed()
    if git("rev-parse", "--is-shallow-repository") == "true":
        subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "--unshallow"])
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["git", "-C", str(ROOT), "bundle", "create", "-q", f"{t}/b", "HEAD", "--branches"], check=True)
        files[BUNDLE] = Path(t, "b").read_bytes()
    files[VIEW] = view(files)
    text = README.format(day=f"{now:%Y-%m-%d}", commit=git("rev-parse", "--short", "HEAD"), title=git("log", "-1", "--format=%s"), zip=top + ".zip")
    files["먼저 읽기.txt"] = b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode()
    files[SUMS] = "".join(f"{sha(b)}  {n}\n" for n, b in sorted(files.items())).encode()
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{top}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n, b in sorted(files.items()):
            i = zipfile.ZipInfo(f"{top}/{n}", now.timetuple()[:6])
            i.compress_type, i.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(i, b)
    out.with_name(out.name + ".sha256.txt").write_text(f"{sha(out.read_bytes())}  {out.name}\n", "utf-8")
    return out


def verify(path):
    bad = []
    say = lambda name, good, more="": (print(("  맞음  " if good else "!!다름  ") + name + (f"  {more}" if more else "")), good or bad.append(name))
    mark, note = sha(path.read_bytes()), path.with_name(path.name + ".sha256.txt")
    print("zip 지문(SHA-256):", mark)
    if note.exists():
        say("함께 둔 지문 파일과", note.read_text("utf-8").split()[0].lower() == mark)
    with zipfile.ZipFile(path) as z:
        say("zip이 손상되지 않음", z.testzip() is None)
        have = {n.split("/", 1)[1]: z.read(n) for n in z.namelist() if not n.endswith("/")}
    listed = dict(reversed(l.split("  ", 1)) for l in have[SUMS].decode().splitlines())
    inside = {n: sha(b) for n, b in have.items() if n != SUMS}
    say(f"zip 속 파일 {len(inside)}개와 지문 목록", inside == listed, ", ".join(n for n in {*inside, *listed} if inside.get(n) != listed.get(n)))
    repo, mine = {n: sha(b) for n, b in committed().items()}, {n: h for n, h in inside.items() if n.startswith("otcnote/")}
    off = sorted(n for n in {*repo, *mine} if repo.get(n) != mine.get(n))
    say(f"저장소의 지금 파일 {len(repo)}개 ({git('rev-parse', '--short', 'HEAD')})와", not off, "다른 파일: " + ", ".join(off) if off else "")
    with tempfile.TemporaryDirectory() as t:
        Path(t, "b").write_bytes(have[BUNDLE])
        r = subprocess.run(["git", "clone", "-q", f"{t}/b", f"{t}/c"], stderr=subprocess.PIPE)
        n = subprocess.run(["git", "-C", f"{t}/c", "rev-list", "--count", "HEAD"], stdout=subprocess.PIPE).stdout.decode().strip() if not r.returncode else "0"
        say("변경 기록을 되살릴 수 있음", not r.returncode, f"{n}번의 변경")
    print("모두 맞음" if not bad else "다른 것이 있음: " + " / ".join(bad))
    return bool(bad)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        sys.exit(verify(Path(sys.argv[sys.argv.index("--verify") + 1])))
    out = make(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()))
    print("만듦:", out, f"({out.stat().st_size // 1024} KB)")
    sys.exit(verify(out))

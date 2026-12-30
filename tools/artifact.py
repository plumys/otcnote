"""claude.ai 아티팩트에 올릴 네 파일을 사이트 파일에서 만든다.

    python3 tools/artifact.py ../otc-artifact     폴더를 안 적으면 임시 폴더(claude.ai는 임시 폴더의 파일을 올리지 못함)

휴대폰 저장과 홈 화면에 관한 것만 빼고, 글꼴은 font.css 안에 넣는다. 화면과 동작은 사이트와 같다.
"""
import base64, re, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def cut(pattern, new, text, count):
    text, n = re.subn(pattern, new, text, flags=re.S)
    assert n == count, f"index.html의 모양이 바뀌어 만들 수 없음. 이 파일을 함께 고칠 것: {pattern[:50]} ({n}곳)"
    return text


def build(out):
    page = (ROOT / "index.html").read_text("utf-8")
    fonts = re.search(r"<style>\n(/\* OTC Note Sans.*?)</style>", page, re.S)
    data = lambda m: "url(data:font/woff2;base64," + base64.b64encode((ROOT / m[1]).read_bytes()).decode() + ")"
    css = re.sub(r"url\((note-\w+\.woff2)\?v=\w+\)", data, fonts[1])
    page = page.replace(fonts[0], '<link rel="stylesheet" href="font.css">')
    page = cut(r",viewport-fit=cover", "", page, 1)
    page = re.sub(r'<(?:meta name="(?:robots|theme-color|mobile-web|apple-mobile)|link rel="(?:manifest|apple-touch-icon|icon|preload)")[^>]*>\n', "", page)
    page = cut(r'<style>\n\.g1\{padding-top:env.*?</style>\n<script>if\("serviceWorker".*?</script>\n', "", page, 1)
    page = cut(r"drugs\.json\?v=\w+", "data/drugs.json", page, 1)
    page = cut(r"offlabel\.json\?v=\w+", "data/offlabel.json", page, 1)
    (out / "data").mkdir(parents=True, exist_ok=True)
    for name, text in (("index.html", page.encode()), ("font.css", css.encode()), *((f"data/{n}", (ROOT / n).read_bytes()) for n in ("drugs.json", "offlabel.json"))):
        (out / name).write_bytes(text)
    return out


if __name__ == "__main__":
    out = build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "otc-artifact")
    print("만든 곳:", out, "| index.html, font.css, data/drugs.json, data/offlabel.json")

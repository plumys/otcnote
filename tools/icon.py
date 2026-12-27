"""아이콘을 만든다. 끝나면 tools/version.py 실행.

    python3 tools/icon.py

모양은 화면 제목 왼쪽의 검색 단추와 같다(원 안의 파란 돋보기). 두 종류가 있다.
  icon-180/192/512.png  홈 화면 앱 아이콘. 흰 바탕(투명하면 아이폰이 검게 채운다)
  icon-tab.svg/png      브라우저 탭 아이콘. 투명 바탕에 칸을 꽉 채우고, 어두운 탭에서는 밝은 파랑
필요한 것: pip install playwright 와 크롬
"""
from pathlib import Path

from check import launch
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def draw(radius, ring, zoom, lens, back="", style="", size=""):
    """radius 원 반지름, ring 원 두께, zoom 돋보기 크기, lens 돋보기 선 두께 (전체 100 기준)"""
    o = f"{50 - 14.4 * zoom:.6g}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"{size}>{style}{back}<g fill="none" stroke="#1f5fd9" stroke-linecap="round">'
            f'<circle cx="50" cy="50" r="{radius}" stroke-width="{ring}"/><g transform="translate({o} {o}) scale({zoom})" stroke-width="{lens}">'
            '<circle cx="12" cy="12" r="8"/><path d="m18.2 18.2 6.3 6.3"/></g></g></svg>')


APP = draw(36, 4.4, 1.86, 3.1, back='<rect width="100" height="100" fill="#fff"/>', size=' width="100%" height="100%" style="display:block"')
TAB = dict(radius=46, ring=7, zoom=2.5, lens=3.5)
DARK = "<style>g{stroke:#1f5fd9}@media(prefers-color-scheme:dark){g{stroke:#8ab0ff}}</style>"

if __name__ == "__main__":
    (ROOT / "icon-tab.svg").write_text(draw(**TAB, style=DARK), "utf-8")
    with sync_playwright() as p:
        b = launch(p)
        for n in (180, 192, 512):
            g = b.new_page(viewport={"width": n, "height": n})
            g.set_content('<body style="margin:0">' + APP)
            g.screenshot(path=ROOT / f"icon-{n}.png")
        g = b.new_page(viewport={"width": 96, "height": 96})
        g.set_content("<style>body{margin:0}svg{display:block;width:96px}</style>" + draw(**TAB))
        g.screenshot(path=ROOT / "icon-tab.png", omit_background=True)
        b.close()
    print("만듦: icon-180/192/512.png, icon-tab.svg, icon-tab.png")

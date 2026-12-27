"""Tworzy banery z szablonu SVG w przeglądarce Edge. Uruchom po zmianie tytułów lub kolorów."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
OUTPUT = Path(__file__).resolve().parents[1] / "banners"
GOLD, NAVY, WAR = ("#16243d", "#0a1222"), ("#12305a", "#081428"), ("#5a1418", "#1c0709")

SHIELD = '<path d="M0-62 52-44V2C52 38 26 58 0 70-26 58-52 38-52 2V-44Z"/>'
SWORD = (
    '<path d="M0-74 8-60V22H-8V-60Z"/><path d="M-26 22H26V31H-26Z"/>'
    '<path d="M-5 31H5V56H-5Z"/><circle cy="62" r="8"/>'
)
ICONS = {
    "castle": '<path d="M-60 55V-20H-46V-34H-34V-20H-22V-50H-10V-64H10V-50H22V-20H34V-34H46V-20H60'
    'V55H14V28A14 14 0 0 0-14 28V55Z"/>',
    "scroll": '<path d="M-44-56H36a14 14 0 0 1 14 14v8H34V44a14 14 0 0 1-14 14H-50a14 14 0 0 0 14-14'
    'V-42a14 14 0 0 1-8-14Z"/><path d="M-20-26H20M-20-6H20M-20 14H8" stroke="#0a1222" '
    'stroke-width="6" fill="none"/>',
    "horn": '<path d="M-58-14 30-52V48L-58 14Z"/><path d="M38-52h12V48H38Z"/>'
    '<path d="M-40 22-30 56H-12L-22 28Z"/>',
    "swords": f'<g transform="rotate(40)">{SWORD}</g><g transform="rotate(-40)">{SWORD}</g>',
    "shield": f'{SHIELD}<path d="M0-40V46M-34-8H34" stroke="#0a1222" stroke-width="9"/>',
    "book": '<path d="M-4-40C-24-56-46-54-62-48V44c16-6 38-8 58 8Z"/>'
    '<path d="M4-40C24-56 46-54 62-48V44C46 38 24 36 4 52Z"/>',
    "chest": '<path d="M-56-8V-20a30 30 0 0 1 30-30H26a30 30 0 0 1 30 30V-8Z"/>'
    '<path d="M-56 0H-14V14H14V0H56V50H-56Z"/><path d="M-8-6H8V8H-8Z"/>',
    "crown": '<path d="M-58 40-66-34-32-4 0-54 32-4 66-34 58 40Z"/><path d="M-58 47H58V60H-58Z"/>',
    "banner": '<path d="M-46-62h8V66h-8Z"/><path d="M-32-56H56L36-22 56 12H-32Z"/>',
}
BANNERS = {
    "welcome": ("FARYZEUSZE", "KINGDOM 4254 · ALLIANCE [BZW]", "castle", GOLD),
    "rules": ("REGULAMIN", "RULES OF THE ALLIANCE", "scroll", NAVY),
    "announcements": ("OGŁOSZENIA", "ROYAL DECREES", "horn", GOLD),
    "community": ("TAWERNA", "COMMUNITY HALL", "banner", NAVY),
    "alliance": ("SOJUSZ", "ALLIANCE ORDERS", "shield", WAR),
    "academy": ("AKADEMIA", "ACADEMY OF KNOWLEDGE", "book", NAVY),
    "commanders": ("DOWÓDCY", "HALL OF COMMANDERS", "swords", WAR),
    "events": ("WYDARZENIA", "GAME EVENTS & REWARDS", "chest", GOLD),
    "leadership": ("RADA SOJUSZU", "WAR COUNCIL · R4 & R5", "crown", WAR),
}

TOWERS = "".join(
    f'<path d="M{x} 400V{y}h10v-12h12v12h12v-12h12v12h12v-12h12v12h10V400Z"/>'
    for x, y in ((20, 300), (150, 250), (330, 320), (1190, 310), (1370, 245), (1500, 300))
)


def svg(title: str, subtitle: str, icon: str, colours: tuple[str, str]) -> str:
    light, dark = colours
    rays = "".join(
        f'<path d="M800 210 {760 + 80 * (i % 2)}-900 {840 - 80 * (i % 2)}-900Z" '
        f'transform="rotate({i * 15} 800 210)"/>'
        for i in range(24)
    )
    corner = '<path d="M0 60V0H60M14 46V14H46M0 0 30 30" fill="none" stroke-width="4"/>'
    corners = "".join(
        f'<g transform="translate({x} {y}) scale({sx} {sy})">{corner}</g>'
        for x, y, sx, sy in ((26, 26, 1, 1), (1574, 26, -1, 1), (26, 374, 1, -1), (1574, 374, -1, -1))
    )
    subtitle = subtitle.replace("&", "&amp;")
    return f"""<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:{dark}}}
svg{{display:block}}</style>
<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="400" viewBox="0 0 1600 400">
<defs>
<radialGradient id="bg" cx="50%" cy="50%" r="65%"><stop offset="0" stop-color="{light}"/>
<stop offset="1" stop-color="{dark}"/></radialGradient>
<linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff0b3"/>
<stop offset=".45" stop-color="#e2b13c"/><stop offset=".55" stop-color="#b57f1c"/>
<stop offset="1" stop-color="#f3d27a"/></linearGradient>
<filter id="s"><feDropShadow dx="0" dy="5" stdDeviation="5" flood-opacity=".7"/></filter>
</defs>
<rect width="1600" height="400" fill="url(#bg)"/>
<g fill="#f3d27a" opacity=".05">{rays}</g>
<g fill="#000" opacity=".35">{TOWERS}</g>
<g stroke="url(#gold)" fill="none"><rect x="14" y="14" width="1572" height="372" stroke-width="5"/>
<rect x="24" y="24" width="1552" height="352" stroke-width="1.5"/></g>
<g stroke="#e2b13c">{corners}</g>
<g transform="translate(800 105) scale(.95)" fill="url(#gold)" filter="url(#s)">{ICONS[icon]}</g>
<text x="800" y="272" text-anchor="middle" font-family="Palatino Linotype, Georgia, serif"
 font-weight="700" font-size="104" letter-spacing="12" fill="url(#gold)" filter="url(#s)">{title}</text>
<g fill="url(#gold)"><path d="M420 305H740L760 308 740 311H420Z"/>
<path d="M1180 305H860L840 308 860 311H1180Z"/><path d="M800 296 812 308 800 320 788 308Z"/></g>
<text x="800" y="352" text-anchor="middle" font-family="Palatino Linotype, Georgia, serif"
 font-size="30" letter-spacing="8" fill="#f4e4b8">{subtitle}</text></svg>"""


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        for name, spec in BANNERS.items():
            page = Path(folder) / f"{name}.html"
            page.write_text(svg(*spec), encoding="utf-8")
            command = [
                str(EDGE),
                "--headless",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--user-data-dir={folder}/profile",
                "--window-size=1600,400",
                f"--screenshot={OUTPUT / f'{name}.png'}",
                page.as_uri(),
            ]
            subprocess.run(command, check=True, capture_output=True, timeout=60)  # noqa: S603


if __name__ == "__main__":
    main()

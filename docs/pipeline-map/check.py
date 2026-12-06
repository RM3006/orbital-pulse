"""Check a built pipeline map in a real browser: desktop, phone and print.

It opens every box, selects every line, tries every view, a deep link, the phone layout and
the print layout, and fails on any console error. Screenshots for a visual review are saved
in a folder.

Needs Playwright (pip install playwright) and an installed Microsoft Edge or Google Chrome.
The map itself does not need any of this.

Usage:
    python check.py MAP_HTML [--channel msedge|chrome] [--shots DIR]

Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

# Scroll a line into view and return the screen point in the middle of its click path.
LINE_POINT = """(i) => {
  const hit = document.querySelector('#layer g[data-e="' + i + '"] .hit');
  const p = hit.getPointAtLength(hit.getTotalLength() / 2);
  let m = hit.getScreenCTM();
  if (!document.body.classList.contains('phone')) {
    document.getElementById('scroller').scrollLeft += p.x * m.a + m.e - innerWidth / 2;
  }
  window.scrollBy(0, p.y * m.d + m.f - innerHeight / 2);
  m = hit.getScreenCTM();
  return [p.x * m.a + m.e, p.y * m.d + m.f];
}"""
SELECTION = """() => ({
  on: document.getElementById('stage').classList.contains('sel'),
  boxes: document.querySelectorAll('.node.lk').length,
})"""


class Report:
    def __init__(self) -> None:
        self.failures = 0

    def check(self, ok: bool, what: str, detail: str = "") -> None:
        print(f"{'PASS' if ok else 'FAIL'}  {what}{f'  ({detail})' if detail and not ok else ''}")
        if not ok:
            self.failures += 1


def watch(page: Page, errors: list[str]) -> None:
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)


def desktop(page: Page, url: str, shots: Path, report: Report) -> None:
    page.goto(url)
    page.wait_for_timeout(700)
    page.screenshot(path=str(shots / "desktop-first-screen.png"))
    ids = page.evaluate("[...document.querySelectorAll('.node')].map(n => n.dataset.id)")

    empty = []
    for node_id in ids:
        page.evaluate(f"document.querySelector('.node[data-id=\"{node_id}\"] .head-btn').click()")
        page.wait_for_timeout(120)
        text = page.evaluate(f"(document.getElementById('d-{node_id}') || {{}}).innerText || ''")
        if len(text.strip()) < 40 or "undefined" in text:
            empty.append(node_id)
        page.keyboard.press("Escape")
    report.check(
        not empty, f"every box opens with its details ({len(ids)} boxes)", ", ".join(empty)
    )
    report.check(
        page.evaluate("document.querySelectorAll('.node.open').length") == 0,
        "Escape closes the open box",
    )

    lines = page.evaluate("[...document.querySelectorAll('#layer g.pick')].map(g => +g.dataset.e)")
    wrong = []
    for i in lines:
        x, y = page.evaluate(LINE_POINT, i)
        page.mouse.click(x, y)
        page.wait_for_timeout(80)
        state = page.evaluate(SELECTION)
        if not (state["on"] and state["boxes"] == 2):
            wrong.append(str(i))
        page.keyboard.press("Escape")
    report.check(
        not wrong, f"every line selects its two boxes ({len(lines)} lines)", ", ".join(wrong)
    )

    buttons = page.evaluate("[...document.querySelectorAll('#seg button')].map(b => b.dataset.v)")
    bad_views = []
    for v in buttons[1:]:
        page.click(f"#seg button[data-v='{v}']")
        page.wait_for_timeout(250)
        faded = page.evaluate("document.querySelectorAll('.node.off').length")
        note = page.evaluate("document.getElementById('view-note').textContent")
        if faded == 0 or not note:
            bad_views.append(v)
        page.screenshot(path=str(shots / f"desktop-view-{v}.png"))
    if buttons:
        page.click("#seg button[data-v='']")
    report.check(
        not bad_views,
        f"every view fades what it does not use ({max(len(buttons) - 1, 0)} views)",
        ", ".join(bad_views),
    )

    page.goto(url + "#" + ids[-1])
    page.wait_for_timeout(700)
    report.check(
        page.evaluate("(document.querySelector('.node.open') || {dataset: {}}).dataset.id")
        == ids[-1],
        "a link to #box-id opens that box",
    )
    page.goto(url)
    page.wait_for_timeout(500)
    width = page.evaluate("document.getElementById('stage').scrollWidth")
    page.set_viewport_size({"width": width, "height": 1000})
    page.wait_for_timeout(400)
    page.screenshot(path=str(shots / "desktop-whole-map.png"))


def phone(page: Page, url: str, shots: Path, report: Report) -> None:
    page.goto(url)
    page.wait_for_timeout(700)
    hidden = page.evaluate(
        "[...document.querySelectorAll('.node:not(.dup)')]"
        ".filter(n => !n.getBoundingClientRect().height).map(n => n.dataset.id)"
    )
    report.check(not hidden, "phone: every box is shown", ", ".join(hidden))
    report.check(
        page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),
        "phone: nothing overflows sideways",
    )
    page.screenshot(path=str(shots / "phone-full.png"), full_page=True)


def printing(page: Page, url: str, shots: Path, report: Report) -> None:
    page.goto(url)
    page.wait_for_timeout(700)
    pdf = page.pdf(format="A4", landscape=True, print_background=True)
    (shots / "print.pdf").write_bytes(pdf)
    pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf))
    page.evaluate("window.__print.before()")
    slices = page.evaluate("document.querySelectorAll('#print .page').length")
    page.evaluate("window.__print.after()")
    report.check(
        pages == slices and pages > 0, f"print: {pages} page(s), one per slice", f"{slices} slices"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a built pipeline map in a browser.")
    parser.add_argument("map_html", type=Path)
    parser.add_argument("--channel", default="msedge", help="msedge (default) or chrome")
    parser.add_argument(
        "--shots", type=Path, default=Path("map-check"), help="folder for screenshots"
    )
    args = parser.parse_args()
    url = args.map_html.resolve().as_uri()
    args.shots.mkdir(parents=True, exist_ok=True)
    report = Report()
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel)
        for size, run in (
            ({"width": 1440, "height": 900}, desktop),
            ({"width": 390, "height": 844}, phone),
            ({"width": 1440, "height": 900}, printing),
        ):
            page = browser.new_page(viewport=size)
            watch(page, errors)
            run(page, url, args.shots, report)
            page.close()
        browser.close()
    report.check(not errors, "no console errors", "; ".join(errors[:3]))
    print(
        f"\n{'All checks passed' if not report.failures else f'{report.failures} check(s) failed'}."
        f" Screenshots and the PDF are in {args.shots}."
    )
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())

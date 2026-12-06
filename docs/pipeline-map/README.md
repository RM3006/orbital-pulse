# Pipeline map source

This folder builds [`docs/pipeline-map.html`](../pipeline-map.html): one HTML page that shows the
weekly run step by step, with what each step reads and writes. The page works offline and
makes no outside request. In the page, select a box to see its details, select a line to see
what it connects, and use the view buttons to follow one path through the run.

| File | What it is | Edit it? |
|---|---|---|
| `map.json` | This project's map: header, boxes, lines, outlines, views and details. | Yes. The only file with project content. |
| `map-format.md` | The format of `map.json`. | No |
| `renderer.html` | The page's design and behaviour, shared with other projects' maps. | Only for a design change |
| `fonts.css` | The three fonts, embedded in the page. | No |
| `FONT-LICENSES.txt` | The fonts' licence, the SIL Open Font License 1.1. | No |
| `build.py` | Checks `map.json` and writes the page. Standard library only. | No |
| `check.py` | Optional checks in a real browser. | No |

The commands to rebuild and check the page are in
[Operations: Pipeline map](../operations.md#pipeline-map).

## When the run changes

1. Edit `map.json` to match the code. [`map-format.md`](map-format.md) describes every field.
2. Set `checked` to today's date.
3. Rebuild the page and check it.
4. Commit `map.json` and the page together.

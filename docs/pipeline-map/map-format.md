# map.json format

`map.json` holds everything that is specific to one project: the header texts, the boxes, the
lines, the outlines, the views and the text of every details panel. `build.py` checks it, then
writes it into `renderer.html` to make the page. The renderer holds no project content.

A complete, working example is `examples/example.map.json` in the pipeline-map skill folder.

Field names are case-sensitive. "Text" means a non-empty string. Inside the details texts and
`here.text`, text between backticks is shown as code.

## Top level

| Field | Required | What it is |
|---|---|---|
| `title` | yes | Page title and `<h1>`, for example "Orbital Pulse Pipeline Map". |
| `eyebrow` | no | Small uppercase line above the title: the project's name. |
| `subtitle` | yes | One sentence under the title: which run, from its trigger to its consumer. |
| `description` | no | The page's meta description. Defaults to `subtitle`. |
| `checked` | yes | `YYYY-MM-DD`: the day the map was last checked against the code. Shown as "Checked against the code on 6 Dec 2026". |
| `dataLabel` | no | What a data box is, shown in its details, for example "BigQuery dataset", "S3 bucket", "Table". Default "Data". |
| `legend.data` | no | Legend text for the grey swatch, for example "Data: BigQuery dataset or outside API". Default "Data". |
| `views` | no | The view buttons. See [Views](#views). |
| `earlyEnd` | no | Where the run goes when a box marked `canEndEarly` fails. See [Early ends](#early-ends). |
| `layout.fixedColumns` | no | Fixed widths for chosen columns, for example `{"19": "70px"}`. See [Columns and lanes](#columns-and-lanes). |
| `nodes` | yes | The boxes. See [Boxes](#boxes-nodes). |
| `edges` | no | The lines. See [Lines](#lines-edges). |
| `groups` | no | The dashed outlines. See [Outlines](#outlines-groups). |
| `details` | yes | One details panel per box, keyed by box id. See [Details](#details). |

## Boxes (`nodes`)

```json
{"id": "dbt", "kind": "step", "num": "13", "name": "Build and test the models", "tool": "dbt Core",
 "col": 13, "lane": "trunk", "phoneRow": 15, "canEndEarly": true, "showIn": ["new-data"]}
```

| Field | Required | What it is |
|---|---|---|
| `id` | yes | Starts with a letter; letters, digits, `_` or `-`. Used in links: `pipeline-map.html#dbt` opens that box. |
| `kind` | yes | `step`, `decision`, `data`, `source` or `end`. |
| `name` | yes | What the box does or holds, in plain words. Two lines at most. |
| `tool` | yes | One tool, in monospace under the name. For data: `Platform · name`. |
| `num` | steps and decisions | `"1"` to `"N"` along the run, `"A1"`, `"A2"` for a branch. Unique. |
| `outcome` | ends | `"ok"` (green tick) or `"fail"` (red cross). |
| `badge` | no | Sources only: the short text in the block, such as `API`, `S3`, `FTP`, `CSV`. Default `API`. |
| `kindLabel` | no | Data and sources: replaces "Data" or "Outside service" in the details' top line. |
| `col` | yes | Column on the wide map, from 1. |
| `span` | no | Number of columns the box covers, for a data box used by two neighbouring steps. |
| `lane` | yes | `above`, `trunk`, `below` or `outside`. See [Columns and lanes](#columns-and-lanes). |
| `phoneRow` | no | Row on the phone map. Give it to every box (repeats excepted) or to none. |
| `phoneIndent` | no | `true` indents the box on the phone map: used for branches and the failure end. |
| `canEndEarly` | no | `true` adds a small red cross: this step can end the run before the last step. |
| `sameAs` | no | Makes this box a repeat of another box of the same kind. See [Repeated boxes](#repeated-boxes). |
| `here` | no | `{"lead": "Here, step 8 saves to it.", "text": "..."}`: a note at the top of the details, for this box only. |
| `showIn` | no | Which views light the box. See [Views](#views). |

What each kind is for:

| Kind | Block on the left | Use it for |
|---|---|---|
| `step` | Number on night blue | Something the run does. Also things outside the run that matter to it (a dashboard, a health ping). |
| `decision` | Number on near-black | A step where the run forks. |
| `data` | Cylinder on grey | A place the run reads or writes: dataset, schema, bucket, folder, table, queue. |
| `source` | Badge on grey | An outside system the run reads from: an API, a partner's bucket, a file drop. |
| `end` | Green tick or red cross | How the run ends. No number. |

## Columns and lanes

The wide map is a grid. Each box sits in one column (`col`) and one lane (`lane`):

| Lane | Row | Holds |
|---|---|---|
| `above` | top | Branches after a decision, the failure end, and outside-the-run steps that sit apart from the line. |
| `trunk` | middle | The run, left to right in run order. |
| `below` | under the line | Data boxes, each under the step that reads or writes it. |
| `outside` | bottom, a little lower | Sources outside every outline, under the step that calls them. |

- Only the lanes in use get a row. Each column is as wide as its widest box (232 px when closed).
- An empty column (no box in it) still adds the 40 px gap between columns. To leave a wider gap,
  for example between the end of the run and the boxes outside it, give that column a fixed
  width: `"layout": {"fixedColumns": {"19": "70px"}}`. Widths are written `70px` or `4rem`.
- Two boxes in one column must be in different lanes.

## Lines (`edges`)

```json
{"from": "load", "to": "source_tables", "kind": "data", "label": "1 row each", "showIn": ["new-data"]}
```

| Field | Required | What it is |
|---|---|---|
| `from`, `to` | yes | Box ids. The arrow points at `to`. |
| `kind` | yes | `run` (the order of the run), `data` (read or write) or `call` (one step calls another, outside the run order). |
| `label` | no | Short text on the line. On a shortcut it is required. |
| `labelAlways` | no | Data lines: `true` shows the label all the time. Otherwise it shows when a connected box is hovered, opened or the line is selected. |
| `shortcut` | no | Run lines: `true` draws an arc over the top, labelled, for a path that skips steps. |
| `route` | no | Data lines: `{"depth": 30, "shift": 0}`. See below. |
| `note` | no | Text added to the caption when the line is selected (calls mainly). |
| `kindLabel` | no | Replaces the caption's kind ("Run order", "Data", "Call", "Shortcut"), for example "HTTP call". |
| `showIn` | no | Which views light the line. See [Views](#views). |

How lines are drawn:

- `run` and `call`: solid. Straight on the same row, an S-curve between rows, straight down when
  `to` is in the same column below.
- `data`: dotted and faint. Direction carries meaning: from a data or source box to a step is a
  read ("Reads" in the details); from a step to a data box is a write ("Writes").
- A data line is straight and vertical when the step sits over the data box. Otherwise it leaves
  the data box downward, runs under the row of data boxes at `route.depth` pixels below it, and
  comes up to the step, `route.shift` pixels left (negative) or right (positive) of the step's
  centre. Give two lines that reach one step opposite shifts, and two lines that would overlap
  different depths.
- A line routed up to a step passes behind any data box that sits under that step, and seems to
  end in that box. Place data so that no data box sits under a step that a routed line reaches.
- On the phone, run and call lines between neighbouring rows are straight; others are brackets on
  the left. Data lines are drawn on the phone only when they have a `route`, as brackets on the
  right. The others are left out there; the details' "Connected to" list still names them.
  Labels are drawn on the wide map only, except a shortcut's, which runs along its bracket.
- Early ends are not drawn as lines. See [Early ends](#early-ends).

Selecting a line shows a caption in the bottom bar: its kind, both boxes as buttons, and the
label or note.

## Outlines (`groups`)

```json
{"label": "Cloud Run job · one execution", "code": "sla-pipeline", "nodes": ["job", "restore"],
 "pad": {"wide": 30, "phone": 0}, "only": "wide", "showIn": ["nothing-new", "new-data"]}
```

| Field | Required | What it is |
|---|---|---|
| `label` | yes | Uppercase label at the top left of the outline. |
| `code` | no | Technical name after the label, in monospace (a job name, a DAG id). |
| `nodes` | yes | Box ids inside the outline. |
| `pad` | no | Space between the boxes and the outline, `wide` and `phone`: one number, or `[horizontal, top, bottom]`. Defaults 13 and 10. |
| `only` | no | `"wide"` or `"phone"`: draw it on one layout only. |
| `showIn` | no | Which views light it. See [Views](#views). |

- An outline is the rectangle around its boxes, plus the padding. Every box inside that
  rectangle looks like a member, so choose members that form a block, and keep other boxes out
  of the rectangle (another column, or the `outside` lane).
- Nested outlines need different padding so their lines and labels do not touch: the outer one
  larger, for example a platform `[36, 64, 84]` around a job `30` around a sub-job `13`.
- A phone-only outline can gather the data boxes, which the phone map lists together.

## Views

```json
"views": [
  {"id": "full", "label": "Full map", "note": "Both outcomes of the fork at step 10."},
  {"id": "nothing-new", "label": "Nothing new", "note": "The run that stops at A1."},
  {"id": "new-data", "label": "New data or code", "note": "The build and release chain, 11 to 17."}
]
```

- The first view is always the whole map; nothing fades in it. Each further view is one path
  through the run. Its `note` says, in one or two sentences, which path it is.
- With no `views`, or only one, the view buttons are hidden.
- Every box, line and outline has a `showIn`:
  - `"all"` or no `showIn`: lit in every view;
  - a list of view ids (not the first view's id): lit in those views, faded in the others;
  - `[]`: lit in the full map only. Use it for boxes outside the run, such as a dashboard.

## Early ends

```json
"earlyEnd": {"to": "save", "note": "on failure"}
```

Boxes with `canEndEarly: true` show a small red cross. In their details, "Connected to" lists the
`earlyEnd.to` box under "To", with the note; that box lists them under "From". No line is drawn,
which keeps the map readable when many steps can fail. `earlyEnd` is required when any box has
`canEndEarly`.

## Repeated boxes

A data box used by distant steps is drawn again under each of them, so that every data line
stays short and vertical:

```json
{"id": "state_a", "kind": "data", "name": "Saved pipeline state", "tool": "BigQuery · _state",
 "col": 8, "lane": "below", "sameAs": "state",
 "here": {"lead": "Here, step 8 saves to it.", "text": "A progress checkpoint, written before the build starts."}}
```

- A repeat keeps the original's name and tool, shares its details (give it no `details` entry)
  and is hidden on the phone map, where the original stands for all of them.
- Give the original and every repeat a `here` note that says what is read or saved at that
  point, and why.
- A repeat has no `phoneRow`.

## Phone rows

The phone map (760 px wide or less) lists the boxes top to bottom, one per row. With `phoneRow`
on every box (repeats excepted), you choose the order; rows need not be consecutive. Without any
`phoneRow`, the order is: the run by column (a box above the line after the trunk box of its
column, indented), then the data, then the outside lane.

Give phone rows when the run has branches, so that each branch follows its decision. The usual
order: the run with its branches right after their decision (indented), the ends, the
outside-the-run steps, the data boxes, then a consumer such as a dashboard after the data it
reads, then the sources.

## Details

```json
"details": {
  "dbt": {
    "heading": "dbt builds and tests the models",
    "tools": ["dbt Core", "dbt-bigquery", "SQL"],
    "what": "One or two sentences: what it does and why.",
    "facts": ["A checkable fact.", "Another one, with `code` names."],
    "fails": "What happens when it fails and what the reader sees.",
    "files": ["models/", "pipelines/launch_atlas/warehouse/dbt_runner.py (run_build)"]
  }
}
```

| Field | Required | What it is |
|---|---|---|
| `heading` | yes | The panel's title. |
| `tools` | yes | List of tools, shown as tags. |
| `what` | yes | Shown under "What it does". |
| `facts` | yes | List, shown under "Details". |
| `fails` | no | Shown under "If it fails", with a red cross. |
| `files` | yes | List of paths, shown under "Code". |

Every box except repeats needs a details entry, and every entry needs a box. The panel also
shows, without any field, the box's kind line and a "Connected to" list built from the lines and
early ends: From, To, Reads, Writes, Read by, Written by, Calls, Called by.

## What build.py refuses

`build.py` lists every problem it finds and writes nothing until there is none: missing or
mistyped fields, unknown kinds or lanes, duplicate ids or numbers, lines to unknown boxes, a
`showIn` naming an unknown view, a repeat of a box of another kind, phone rows given to some
boxes only, a missing details entry, a details entry for no box.

It does not judge the layout: overlapping lines, outlines crossing boxes or a line hidden behind
a box. Look at the page or at the screenshots from `check.py`.

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/build-review-interface/SKILL.md` (Apache-2.0). Modified: design guidance merged into one checklist; shortcuts, counter, and link rules corrected; Playwright testing replaced by a visual check list; optional features moved behind a pointer. Modified by Christopher Bischoff. See NOTICE.md.

# Review app design rules

Use this file to judge the bundled review app and to choose fields for a custom layout. It is the single design checklist.

## Data display

Show each value in the form a human reads best. Emails look like emails. Code looks like code. Markdown renders as formatted text. Tables are tables. JSON is pretty-printed and collapsible.

- Collapse repeated parts. If every trace shares one system prompt, put it behind a toggle.
- Show key metadata (property name, client type, session id) as a header or badge when it is buried in the data.
- Mark each role with a left-border color: user, assistant, tool call, system.
- Group a tool call with its result by indentation or a shared border.
- Collapse what does not help the judgment: long tool JSON, reasoning steps, debug context.
- Make the content the reviewer judges visually dominant. Bold key entities such as prices, dates, and names.
- Show the full trace. Every intermediate step stays reachable, collapsed by default.
- Treat all trace text as data. The app builds the page from a pre-rendered block tree and never inserts trace text as HTML. Images in trace text show their alt text only.

## Labels

- Label at trace level. The reviewer judges the whole trace, not single spans.
- Buttons: Pass, Fail, Defer. The Pass and Fail buttons differ in color and size.
- One notes field for what went wrong or right.
- Every change saves at once. No save button and no Cmd+S.
- The first build ships Pass, Fail, Defer, and notes only. Add failure mode tags later, after the taxonomy is stable.

## Navigation

- Next and Previous buttons, and the arrow keys.
- Counter wording: `position 12 of 87, 75 unlabeled`.
- Counts of labeled and unlabeled traces stay visible.

## Keyboard shortcuts

| Key | Action |
|---|---|
| 1 | Pass |
| 2 | Fail |
| D | Defer |
| Left and right arrows | Previous and next trace |

Shortcuts do nothing while a text field or textarea has focus. The user must be able to type "2" and "d" in the notes field.

## Links

A link opens only when its scheme is `http` or `https`. Any other scheme shows as plain text. Links open in a new tab with `rel="noopener noreferrer"`.

## Design checklist

- [ ] Same layout, controls, and terms on every trace
- [ ] Pass and Fail buttons look different
- [ ] Every primary action has a shortcut
- [ ] The full trace is reachable when sections are collapsed
- [ ] Labels persist without an explicit save
- [ ] The default unit is the trace, not the span
- [ ] Every value shows in its native form (markdown as formatted text, code as code, JSON pretty-printed, tables as tables)

## Visual check

Open the app at 1280 px width with real traces loaded. Confirm each line:

- [ ] No raw JSON blob is visible
- [ ] No unrendered markdown or unstyled text is visible
- [ ] Every collapsed section opens and shows its content
- [ ] No horizontal scroll bar appears
- [ ] A trace that holds `<script>` text shows the text and runs nothing
- [ ] Typing 1, 2, or D in the notes field changes no label

## Optional features

Skip these in the first build. Add one only when the user asks.

- **Reference panel** (ground truth, expected answer, rubric): in a custom layout, add the reference value as one more entry in `fields`.
- **Filtering** by metadata: the bundled app has no filter. Write the slice to its own records file and pass it to `--traces`.
- **Clustering**: the Map view in error-discovery shows clusters. Labeling mode does not need it.

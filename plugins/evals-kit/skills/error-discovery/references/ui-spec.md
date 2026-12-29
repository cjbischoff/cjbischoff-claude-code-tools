> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/error-discovery/SKILL.md` (Apache-2.0). Modified: phases 2 and 3 merged into one description of the bundled app, dataset-specific examples removed, and markdown, syntax highlighting, and CDN libraries replaced by server-side rendering. Modified by Christopher Bischoff. See NOTICE.md.

# Review app spec

What the bundled review app shows. The app ships with the plugin. You do not write it. Use this file to explain the app to the user or to judge a request to change it. The app follows the system light or dark theme.

## Encoding rules

The app maps each dimension of variation to one visual channel and never uses one channel for two things.

| Channel | Encodes | What the app does |
|---|---|---|
| Color hue | Message role in the content view, cluster in the map | A colored left border marks the role of each step: `user`, `assistant`, `tool`, `system`. Map nodes take one of 10 cluster colors. Hue never encodes a quantity. |
| Opacity | Sample status in the map | Sampled nodes are fully opaque. The rest are faded. |
| Stroke | Review status in the map | A reviewed node has a dark outline. |
| Typography | Content type | Prose in a proportional font. Code and preformatted text in a monospace font, slightly smaller. |
| Container | One step | Each step is a bordered card with a header that names the role, type, and tool name. |

The app does not fade text by role. A system message, a tool result, or a thinking block can hold the fault, so every step has full opacity.

## Layout

Three views, chosen from the top bar. The bar also shows a status line (Saved, Save failed).

### Content view

Three columns: the list of sample traces, the trace, and a side panel.

- **List.** Each sample shows its id, the reason it was picked, and "done" once reviewed. Click to open. Previous and Next buttons move through the list.
- **Trace.** Without `steps`, the body shows `input`, then `output`. The server turns trace text into a block tree. The app builds the page from that tree and sets text only. A raw tag in a trace shows as plain text. A link opens only for `http` and `https`.
- **Highlights.** A note on selected text highlights that text in yellow. A suggestion highlights in blue. A note whose quote no longer matches shows a "quote not found" badge in the side panel.
- **Notes.** The user selects text in a step, then clicks "Add note on selection". A selection that overlaps another match asks for a longer phrase. "Add note on whole trace" adds a note with no quote. Each note has a text box that saves as the user types, and a Delete button.
- **Done.** "Done reviewing" marks the trace reviewed. A second click undoes it.
- **Suggestions.** The side panel lists suggestions for the open trace only after the user marks it reviewed. Each shows the failure mode, the quote, and the reason, with Accept and Dismiss buttons.
- **Save.** The app saves on every change. There is no save key.

### Map view

- A 2-D scatter of all traces, projected with PCA, in a square plot.
- Nodes take the color of their cluster. A legend lists each cluster with its size and reviewed count.
- Hover shows the trace id and cluster as a tooltip.
- Click on a node, or Enter with a node focused, opens that trace in the content view.

### Progress view

- A table of counts: samples, reviewed traces, notes.
- The failure modes the agent pushed, each with its count and definition, under a line that says counts come from diversity sampling, not prevalence.

## What the app does not have

- No quality dropdowns or forms during error discovery. Notes are free text.
- No markdown library, no syntax highlighter, and no outside network request. The page loads only its own files.
- No diff view, no line numbers, no hover linking between notes and highlights, and no bulk accept for suggestions.

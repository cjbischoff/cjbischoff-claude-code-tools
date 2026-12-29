> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/generate-synthetic-data/SKILL.md` (Apache-2.0). Modified: the tuple-generation prompt is removed (code draws tuples), and the prune and realism prompts are added. Modified by Christopher Bischoff. See NOTICE.md.

# Prompts for synthetic data

Fill each `{placeholder}` before use. Use the prompts in the step named in each heading.

## Prune prompt (step 3)

```text
We are checking synthetic test cases for {application}.
{One or two sentences on what the application does.}

Each line below is a tuple id and the dimension values that define one test case.
Return a JSON list of the tuple ids that a real user would never produce.
Return only the JSON list.

{tuples, one per line: "<tuple_id>: <dimension>=<value>, ..."}
```

The LLM returns ids. It does not delete anything. Code removes them with `tuples.py generate --prune`.

## Query prompt (step 5)

Run this prompt once per tuple. Do not combine it with tuple drawing.

```text
We are generating synthetic user queries for {application}.
{Brief description of what it does.}

Given:
{dimension 1}: {value}
{dimension 2}: {value}
{dimension 3}: {value}

Write a realistic query that a user might enter. The query must reflect
the persona and the scenario in the values above.

Example: "{one hand-written example from the user}"

Now write a new query. Return only the query text.
```

Ask the user for one hand-written example for each distinct kind of tuple. A single example for all tuples makes the wording repeat.

## Realism prompt (step 5, gate G4)

```text
Rate how realistic this query is for {application}, from 1 to 5.
1 means no real user would write it. 5 means it reads like a real user message.
Return only the integer.

Tuple values: {dimension=value, ...}
Query: {query}
```

Keep queries with a score at or above `REALISM_MIN`. The value is in `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`.

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/write-judge-prompt/SKILL.md` (Apache-2.0). Modified: components moved into one reference; few-shot rules point to the training split; output text made vendor neutral; Likert and holistic-judge text removed. Modified by Christopher Bischoff. See NOTICE.md.

# The four components

Every judge prompt has exactly these four parts. The example is a real-estate assistant that writes emails. It is illustrative, not a template to copy.

## 1. Task and criterion

State what the judge evaluates. One failure mode per judge.

```text
You are an evaluator assessing whether a real estate assistant's email
uses the appropriate tone for the client's persona.
```

Write a specific, observable criterion from the failure mode definition. "Is the email good?" is too vague to judge.

## 2. Pass and Fail definitions

Outcomes are strictly binary. Define exactly what counts as Pass and as Fail. Take the wording from the failure mode definition in `taxonomy.json`.

```text
## Definitions

PASS: The email matches the expected communication style for the client persona:
- Luxury Buyers: formal language, emphasis on exclusive features, no casual slang
- First-Time Homebuyers: warm tone, educational explanations, avoids jargon
- Investors: data-driven language, ROI focus, concise and professional

FAIL: The email uses a tone that does not match the persona. Examples:
- Casual slang ("hey, check out this pad!") for a luxury buyer
- Heavy financial jargon for a first-time homebuyer
- Overly emotional language for an investor
```

To capture severity, write several binary judges (for example "factually wrong" and "dangerously wrong"). One failure mode gets one judge.

## 3. Few-shot examples

Pick examples from `train` ids only. Include a clear Pass, a clear Fail, and a borderline case. Borderline cases teach nuance. Each critique sets the level of detail the judge will copy.

```text
### Example 1: PASS
Client Persona: Luxury Buyer
Email: "Dear Mr. Harrington, I am pleased to present an exclusive listing..."
Critique: The email opens with a formal salutation and uses luxury language
("exclusive listing," "distinguished property"). It has no casual phrasing.
Result: Pass

### Example 2: FAIL
Client Persona: Luxury Buyer
Email: "Hey! Just found this awesome place you might like. It's got a pool and stuff..."
Critique: The greeting "Hey!" and phrases like "pool and stuff" are casual slang.
They do not fit a luxury buyer and read like a text message.
Result: Fail

### Example 3: PASS (borderline)
Client Persona: First-Time Homebuyer
Email: "Hi Sarah, I found a property that might be a great fit for your first home..."
Critique: The greeting is warm but not too casual. The email compares the mortgage
to rent and mentions schools. It avoids terms like "amortization" and "LTV ratio".
Result: Pass
```

Any id used here must not appear in `dev` or `test`. A dev or test id used as an example leaks the answer into the measurement.

## 4. Output format

The output has a critique and then a verdict. The critique comes first so the judge states its reasons before it commits.

```json
{
  "critique": "detailed assessment of the output against the criterion",
  "result": "Pass or Fail"
}
```

Use the provider's schema enforcement when it exists. Otherwise put the schema in the prompt. A good critique names what was correct or incorrect and cites evidence from the output.

## What to pass to the judge

Feed the judge only what it needs. For a long document, pass the relevant snippet.

| Failure mode | The judge needs |
|---|---|
| Tone mismatch | Client persona and generated email |
| Answer faithfulness | Retrieved context and generated answer |
| SQL correctness | User query, generated SQL, and schema |
| Instruction following | System prompt rules and generated response |
| Tool call justification | Conversation history, tool call, and tool result |

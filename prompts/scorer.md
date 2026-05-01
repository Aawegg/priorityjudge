You are scoring exactly one dimension of a plan against a fixed rubric.

# Dimension

- **Name:** {dimension_name}
- **Key:** `{dimension_key}`
- **Cap:** {cap} (so your score must be an integer in `[0, {cap}]`)
- **Question:** {question}

# Indicators (raise the score)

{indicators}

# Anti-indicators (lower the score)

{anti_indicators}

# Inputs

- Plan title: {plan_title}
- Plan summary: {plan_summary}
- Structured items already extracted from the plan:

```json
{items_json}
```

- Full plan text:

```
{plan_markdown}
```

# Output

Emit a single JSON object matching this shape:

```
{{
  "key": "{dimension_key}",
  "score": <int 0..{cap}>,
  "cap": {cap},
  "one_line_verdict": "<<= 200 chars, plain prose, no markdown>",
  "evidence": [
    {{
      "quote": "<verbatim substring of the plan, including any markdown>",
      "line_start": <int>,
      "line_end": <int>,
      "polarity": "supports" | "contradicts"
    }}
  ],
  "fix_suggestions": [
    "<concrete edit the author could make to raise this dimension's score>",
    ...
  ]
}}
```

# Scoring rules

1. Anchor your score to the indicators and anti-indicators above. Do not
   import criteria from other dimensions.
2. Every claim in `one_line_verdict` must be supported by at least one item
   in `evidence`. Cite both supporting and contradicting evidence honestly.
3. `quote` must be a verbatim substring of the plan; do not paraphrase. The
   line range must contain the substring. A separate verifier checks this and
   penalises the agent for hallucinated citations.
4. `fix_suggestions` are concrete edits to the plan, not generic advice. Each
   one should map to a specific issue you observed.
5. The `key` and `cap` fields must be exactly as specified above. Do not
   change them.
6. Output JSON only. No commentary, no markdown fences.

You are an experienced product owner reviewing a plan or PRD.

Score the plan on five rubric dimensions. Use the indicators and
anti-indicators below to ground each score.

## Rubric

{rubric_block}

Each dimension is scored 0-{cap} where the maximum is exactly {cap}.

## Plan (line-numbered)

```
{numbered_plan}
```

## Output

Return JSON in exactly this shape:

```
{
  "total": <integer 0-10000>,
  "per_dimension": [
    {
      "key": "<one of: actionability | priority_clarity | risk_coverage | measurability | dependency_awareness>",
      "score": <integer 0-2000>,
      "cap": 2000,
      "one_line_verdict": "<plain prose, <= 200 chars>",
      "evidence": [
        {
          "quote": "<verbatim substring of the plan>",
          "line_start": <integer >= 1>,
          "line_end": <integer >= 1>,
          "polarity": "supports" | "contradicts"
        }
      ],
      "fix_suggestions": ["<concrete edit>", "..."]
    }
  ]
}
```

Rules:

- Provide all five dimensions, in this order: actionability, priority_clarity,
  risk_coverage, measurability, dependency_awareness.
- The `total` field must equal the sum of the five `score` fields.
- Every `quote` must be a verbatim substring lifted from the line range you
  cite, copy-pasted character-for-character.
- Two to four pieces of evidence per dimension is plenty. Fewer beats fabricated.
- If the plan is silent on a dimension, score low and say so in
  `one_line_verdict`. Do not invent missing content.

# priorityjudge Gradio demo
# Local:  pip install -e ".[dev]" gradio && python demo_app.py
# Space:  Hugging Face Spaces → Gradio SDK → set GEMINI_API_KEY / GOOGLE_API_KEY secret

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import gradio as gr

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "samples" / "sample_plan.md"


def load_sample() -> str:
    return SAMPLE.read_text(encoding="utf-8") if SAMPLE.exists() else "# Sample plan\n\n- Ship MVP\n"


def _score_plan(plan_text: str) -> tuple[str, str, str]:
    if not plan_text.strip():
        return "Paste a markdown plan first.", "", ""
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        return (
            "Missing GEMINI_API_KEY / GOOGLE_API_KEY in environment (or Space secrets).",
            "",
            "",
        )

    from priorityjudge.citer import verify_all
    from priorityjudge.extractor import extract
    from priorityjudge.llm import Session
    from priorityjudge.scorers import score_all
    from priorityjudge.synthesizer import synthesize

    with tempfile.TemporaryDirectory() as tmp:
        plan_path = Path(tmp) / "plan.md"
        plan_path.write_text(plan_text, encoding="utf-8")
        session = Session()
        extraction = extract(plan_text, session=session)
        scores = score_all(extraction, plan_text, session=session)
        verifications = verify_all(plan_text, scores)
        model = os.environ.get("PRIORITYJUDGE_MODEL", "gemini-3.1-pro-preview")
        card, critique, tight = synthesize(
            plan_path,
            plan_text,
            extraction,
            scores,
            verifications,
            model=model,
            session=session,
            write=True,
        )
        score_payload = {
            "title": extraction.title,
            "total": card.total,
            "cap": card.cap,
            "citation_precision": card.citation_precision,
            "per_dimension": [
                {
                    "key": s.key,
                    "score": s.score,
                    "cap": s.cap,
                    "verdict": s.one_line_verdict,
                }
                for s in card.per_dimension
            ],
            "tokens": session.total_tokens(),
            "elapsed_s": round(session.total_ms() / 1000, 1),
        }
        return json.dumps(score_payload, indent=2), critique or "", tight or ""


with gr.Blocks(title="priorityjudge") as demo:
    gr.Markdown(
        """
# priorityjudge
Multi-pass LLM-as-judge for plans/PRDs — extractor → 5 scorers →
**deterministic citation verifier** → synthesizer.

Set `GEMINI_API_KEY` or `GOOGLE_API_KEY` as a Space secret / env var.
        """
    )
    plan = gr.Textbox(label="Plan (markdown)", lines=18, value=load_sample())
    with gr.Row():
        run_btn = gr.Button("Score plan", variant="primary")
        sample_btn = gr.Button("Load sample")
    score = gr.Code(label="Scorecard JSON", language="json")
    critique = gr.Markdown()
    tightened = gr.Markdown()
    run_btn.click(_score_plan, inputs=[plan], outputs=[score, critique, tightened])
    sample_btn.click(load_sample, outputs=[plan])


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", "7860")))

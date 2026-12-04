import os
import sys
import re
import json
import argparse
import asyncio
from openai import OpenAI

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)
sys.path.insert(0, os.path.join(project_root, "backend"))

from backend.app.agent.graph import app as agent_app


def evaluate_insight_with_llm(client: OpenAI, judge_model: str, insight: dict):
    prompt = f"""
    You are a strict Chief Marketing Officer (CMO) & Marketing Data Science Bar Raiser.
    Evaluate the following automated marketing analysis generated from a campaign report PDF.

    Topic: {insight.get('topic')}
    Channel: {insight.get('channel')}
    Extracted Metrics: {insight.get('extracted_metrics')}
    Attribution Analysis: {insight.get('attribution_analysis')}
    Action Recommendation: {insight.get('action_recommendation')}
    SymPy Math Verification: {insight.get('math_verification')}

    Strict Rubric (0-9 Total):
    1. Data Fidelity & Math Accuracy (0-3): Are KPIs concrete, internally consistent, and verified?
    2. Attribution & Diagnostic Depth (0-3): Does it identify true root causes (funnel drop-off, CPA inflation, channel saturation) instead of restating numbers?
    3. Quantified Actionability (0-3): Are budget shifts, CPA caps, or A/B test hypotheses immediately executable?

    Return ONLY valid JSON:
    {{
        "score": <int 0-9>,
        "reason": "<concise critique>"
    }}
    """
    resp = client.chat.completions.create(
        model=judge_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )
    content = resp.choices[0].message.content.strip()
    match = re.search(r"\{.*\}", content, re.DOTALL)
    parsed = json.loads(match.group(0)) if match else {}
    return parsed.get("score"), parsed.get("reason", "")


async def run_eval(pdf_path: str, num_insights: int, judge_model: str):
    result = await agent_app.ainvoke({"pdf_path": pdf_path, "num_insights": num_insights})
    insights = result.get("final_insights", [])
    api_key = os.environ.get("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError("Please export DASHSCOPE_API_KEY before running evaluation.")

    client = OpenAI(base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", api_key=api_key)
    scores = []
    for idx, item in enumerate(insights, 1):
        score, reason = evaluate_insight_with_llm(client, judge_model, item)
        print(f"[Insight {idx}] Score: {score}/9 | Topic: {item.get('topic')} | Reason: {reason}")
        if score is not None:
            scores.append(score)

    if scores:
        print(f"\n=== Average Marketing Framework Score: {sum(scores)/len(scores):.2f} / 9.0 ===")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf_path", type=str, required=True)
    parser.add_argument("--num_insights", type=int, default=3)
    parser.add_argument("--judge_model", type=str, default="deepseek/deepseek-v3.2")
    args = parser.parse_args()
    asyncio.run(run_eval(args.pdf_path, args.num_insights, args.judge_model))

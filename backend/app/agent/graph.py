import json
import re
from typing import Dict, Any
from langgraph.graph import StateGraph, END
from app.agent.state import MarketingAgentState
from app.agent.tools import (
    parse_pdf_to_images,
    analyze_chart_with_vlm,
    translate_with_base_model,
    verify_marketing_metrics,
)

MAX_ITERATIONS = 3


def _normalize_to_str(val: Any) -> str:
    """Safely normalizes nested dicts/lists returned by VLMs into clean readable strings."""
    if val is None:
        return ""
    if isinstance(val, (str, int, float, bool)):
        return str(val)
    if isinstance(val, list):
        return "; ".join(_normalize_to_str(v) for v in val)
    if isinstance(val, dict):
        return " | ".join(f"{k}: {_normalize_to_str(v)}" for k, v in val.items())
    return str(val)


def _robust_parse_json(raw_text: str) -> Dict[str, Any]:
    """Three-tier fault-tolerant JSON parser for VLM structured outputs."""
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    try:
        return json.loads(text)
    except Exception as e:
        if "control character" in str(e).lower():
            try:
                cleaned = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", text)
                return json.loads(cleaned)
            except Exception:
                pass

    try:
        return json.loads(text, strict=False)
    except Exception:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0), strict=False)
        raise ValueError(f"Unable to recover valid JSON from VLM output: {text[:160]}")


def _sanitize_insight_fields(item: Dict[str, Any]) -> Dict[str, Any]:
    """Ensures all text fields are flat strings so downstream SymPy and React never fail."""
    for key in [
        "topic",
        "channel",
        "extracted_metrics",
        "attribution_analysis",
        "action_recommendation",
        "priority",
    ]:
        if key in item:
            item[key] = _normalize_to_str(item[key])
    return item


def parse_pdf_node(state: MarketingAgentState):
    print("--- [Node 1] Parsing Marketing Report PDF to Images ---")
    images = parse_pdf_to_images(state["pdf_path"])
    return {"pdf_images": images, "iteration": 0}


def generate_insights_node(state: MarketingAgentState):
    print("--- [Node 2] Generator Agent (LoRA Active): Extracting Grounded Insights ---")
    images = state["pdf_images"]
    max_pages = min(len(images), max(1, state.get("num_insights", 3)))
    insights = []

    for i in range(max_pages):
        img_path = images[i]
        prompt = """
        You are a Senior Growth Marketing Strategist and Business Analytics Director.
        Analyze the provided business/marketing report page image and extract 1 high-impact insight.

        CRITICAL ZERO-FABRICATION & GROUNDING RULES (MUST OBEY):
        1. ONLY cite numbers, percentages, dollar figures, company names, and time periods that are
           EXPLICITLY VISIBLE in the image (e.g., CAGR %, GMV, revenue, spend, CTR, CVR, ROAS, CAC).
        2. NEVER invent or hallucinate metrics that are NOT shown in the image.
        3. Express at least one explicit arithmetic verification equation in 'extracted_metrics'
           computed STRICTLY from visible numbers in the image (e.g., "ROAS = 108000 / 60000 = 1.80").
        4. Keep 'channel' accurately tied to the specific business model or channel discussed in the
           selected row/section.
        5. Every JSON value MUST be a flat string (no nested JSON objects or arrays).
        6. Return ONLY valid JSON without markdown fences.

        Format:
        {
            "topic": "Concise, chart-grounded headline",
            "channel": "Exact channel, market, or business model shown in the image",
            "extracted_metrics": "Exact visible figures and arithmetic equations derived ONLY from the image",
            "attribution_analysis": "Root-cause analysis grounded strictly in visual and textual evidence on the page",
            "action_recommendation": "Concrete strategic or A/B pilot recommendation without fabricated baseline numbers",
            "priority": "P0_URGENT"
        }
        """
        try:
            raw_resp = analyze_chart_with_vlm(img_path, prompt)
            item = _sanitize_insight_fields(_robust_parse_json(raw_resp))
            item["image_path"] = img_path
            item["status"] = "draft"
            item["feedback"] = ""
            item["math_verification"] = {}
            insights.append(item)
        except Exception as e:
            print(f"[Generator] Failed on page {i}: {e}")
            continue

    return {"draft_insights": insights}


def verify_insights_node(state: MarketingAgentState):
    print(f"--- [Node 3] Verifier Agent: Grounding & SymPy Audit Round {state['iteration'] + 1} ---")
    drafts = state["draft_insights"]
    verified_list = []

    for item in drafts:
        if item["status"] == "verified":
            verified_list.append(item)
            continue

        math_check = verify_marketing_metrics(item.get("extracted_metrics", ""))
        item["math_verification"] = math_check

        prompt = f"""
        You are a ruthless Fact-Checking Auditor and Analytics Director.
        Audit the marketing insight below AGAINST THE ORIGINAL IMAGE AND the SymPy math result.

        Topic: {item.get('topic')}
        Channel: {item.get('channel')}
        Extracted Metrics: {item.get('extracted_metrics')}
        Attribution Analysis: {item.get('attribution_analysis')}
        Action Recommendation: {item.get('action_recommendation')}
        Symbolic Math Audit Result: {json.dumps(math_check, ensure_ascii=False)}

        Strict Audit Checklist (ANY violation = immediate FAIL):
        1. ZERO-HALLUCINATION VISUAL GROUNDING: Check EVERY number, percentage, dollar amount,
           ROAS, CAC, or budget mentioned across ALL fields above. If ANY metric does NOT exist
           in the image, return FAIL and list every hallucinated number to remove.
        2. ARITHMETIC ACCURACY: Did the SymPy symbolic audit pass (valid=true)? If invalid_equations
           is non-empty, you MUST return FAIL.
        3. STRATEGIC QUALITY: Is the recommendation concrete and grounded in the chart?

        Return ONLY valid JSON:
        {{
            "status": "PASS" or "FAIL",
            "hallucinated_numbers": ["list any numbers NOT found in the image, or empty list []"],
            "feedback": "Exact instructions if FAIL, or 'Approved' if PASS"
        }}
        """
        try:
            raw_resp = analyze_chart_with_vlm(item["image_path"], prompt)
            res = _robust_parse_json(raw_resp)
            hallucinated = res.get("hallucinated_numbers", [])
            has_hallucination = isinstance(hallucinated, list) and len(hallucinated) > 0

            if res.get("status") == "PASS" and math_check["valid"] and not has_hallucination:
                item["status"] = "verified"
                item["feedback"] = _normalize_to_str(res.get("feedback", "Approved"))
            else:
                item["status"] = "needs_revision"
                reasons = [_normalize_to_str(res.get("feedback", "Needs strict visual grounding"))]
                if has_hallucination:
                    reasons.append(f"Remove hallucinated numbers not in image: {hallucinated}")
                if not math_check["valid"]:
                    reasons.append(f"Math Errors: {math_check['invalid_equations']}")
                item["feedback"] = " | ".join(reasons)
        except Exception as e:
            print(f"[Verifier] Audit error: {e}")
            item["status"] = "needs_revision"
            item["feedback"] = f"Verifier JSON parsing error: {str(e)}"

        verified_list.append(item)

    return {"draft_insights": verified_list, "iteration": state["iteration"] + 1}


def revise_insights_node(state: MarketingAgentState):
    print("--- [Node 4] Reviser Agent: Refining Insights ---")
    drafts = state["draft_insights"]
    revised_list = []

    for item in drafts:
        if item["status"] == "verified":
            revised_list.append(item)
            continue

        prompt = f"""
        You are a Senior Business & Marketing Strategist performing a strict fact-check revision.
        Re-read the original image carefully and fix EVERY issue flagged in the Auditor's feedback.

        Original Topic: {item.get('topic')}
        Original Channel: {item.get('channel')}
        Original Metrics: {item.get('extracted_metrics')}
        Original Attribution: {item.get('attribution_analysis')}
        Original Recommendation: {item.get('action_recommendation')}
        Auditor Feedback (MUST FIX ALL): {item.get('feedback')}

        Mandatory Revision Rules:
        1. DELETE every hallucinated number not explicitly shown in the image.
        2. Rebuild 'extracted_metrics' using ONLY numbers visibly printed in the image and valid equations.
        3. Every JSON value MUST be a flat string. Return ONLY valid JSON.

        Format:
        {{
            "topic": "Corrected chart-grounded headline",
            "channel": "Accurate channel/model from image",
            "extracted_metrics": "Strictly visible figures and verified equations",
            "attribution_analysis": "Grounded diagnosis with zero fabricated stats",
            "action_recommendation": "Actionable strategy without invented baseline figures",
            "priority": "{item.get('priority', 'P1_HIGH')}"
        }}
        """
        try:
            raw_resp = analyze_chart_with_vlm(item["image_path"], prompt)
            updated = _sanitize_insight_fields(_robust_parse_json(raw_resp))
            for key in [
                "topic",
                "channel",
                "extracted_metrics",
                "attribution_analysis",
                "action_recommendation",
                "priority",
            ]:
                if key in updated:
                    item[key] = updated[key]
            item["status"] = "draft"
            item["feedback"] = ""
        except Exception as e:
            print(f"[Reviser] Revision error: {e}")

        revised_list.append(item)

    return {"draft_insights": revised_list}


def should_continue(state: MarketingAgentState) -> str:
    drafts = state["draft_insights"]
    iteration = state["iteration"]
    all_verified = all(item["status"] == "verified" for item in drafts)

    if all_verified or iteration >= MAX_ITERATIONS:
        return "end"
    return "revise"


def finalize_node(state: MarketingAgentState):
    """
    Uses PEFT `model.disable_adapter()` on the native Qwen2.5-VL base model to localize
    verified English marketing insights into executive Simplified Chinese (0 extra VRAM).
    """
    print("--- [Node 5] Finalize: Localizing Verified Insights to Chinese via Base Model ---")
    localized_list = []

    for item in state["draft_insights"]:
        translate_prompt = f"""
        你是一位资深互联网增长营销总监与专业中英商业翻译专家。
        请将下方已核验的英文营销审计结果精准翻译并润色为地道、专业、简洁的【简体中文】高管报告。

        严格要求：
        1. 严禁修改、增删任何数字、金额、百分比或公式（例如 $150,000、1.8x、35%、$21K、12.5%、750/6000 必须原样保留）。
        2. 保留标准营销术语缩写：ROAS、CAC、CTR、CVR、GMV、CAGR、SEM、UGC、A/B 测试、UTM、Paid Social。
        3. 仅返回合法 JSON（不要带 markdown 围栏），且严格保留以下 4 个键名：

        待翻译内容：
        - topic: {item.get('topic', '')}
        - channel: {item.get('channel', '')}
        - attribution_analysis: {item.get('attribution_analysis', '')}
        - action_recommendation: {item.get('action_recommendation', '')}

        输出格式：
        {{
            "topic": "中文洞察标题",
            "channel": "中文或中英结合的渠道名称",
            "attribution_analysis": "中文深度根因归因诊断",
            "action_recommendation": "中文量化优化与行动计划"
        }}
        """
        try:
            raw_zh = translate_with_base_model(translate_prompt, max_new_tokens=1024)
            zh_data = _sanitize_insight_fields(_robust_parse_json(raw_zh))
            for k in ["topic", "channel", "attribution_analysis", "action_recommendation"]:
                if zh_data.get(k):
                    item[k] = zh_data[k]
        except Exception as e:
            print(f"[Finalize Localization] Skipped due to error: {e}")

        localized_list.append(item)

    return {"final_insights": localized_list}


workflow = StateGraph(MarketingAgentState)
workflow.add_node("parse_pdf", parse_pdf_node)
workflow.add_node("generate", generate_insights_node)
workflow.add_node("verify", verify_insights_node)
workflow.add_node("revise", revise_insights_node)
workflow.add_node("finalize", finalize_node)

workflow.set_entry_point("parse_pdf")
workflow.add_edge("parse_pdf", "generate")
workflow.add_edge("generate", "verify")
workflow.add_conditional_edges(
    "verify",
    should_continue,
    {"revise": "revise", "end": "finalize"},
)
workflow.add_edge("revise", "verify")
workflow.add_edge("finalize", END)

app = workflow.compile()
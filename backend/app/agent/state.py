from typing import TypedDict, List, Dict, Any


class MarketingInsightItem(TypedDict):
    """Single structured marketing insight extracted from a report PDF page."""
    topic: str                      # Core campaign/channel topic (e.g., "Q3 Paid Search ROAS Drop")
    extracted_metrics: str          # Quantitative metrics & equations from the chart (e.g., "ROAS = 45000 / 15000 = 3.0")
    attribution_analysis: str       # Deep-dive root cause & funnel attribution analysis
    action_recommendation: str      # Quantified budget reallocation / A/B test / creative optimization plan
    priority: str                   # "P0_URGENT" | "P1_HIGH" | "P2_MEDIUM"
    channel: str                    # e.g., "Paid Social", "SEM", "Email/CRM", "Cross-Channel"
    image_path: str                 # Local path to the rendered PDF page PNG for visual grounding
    math_verification: Dict[str, Any]  # SymPy symbolic verification output
    feedback: str                   # Critique & revision instructions from Verifier Agent
    status: str                     # "draft" | "needs_revision" | "verified"


class MarketingAgentState(TypedDict):
    """Shared global state flowing through the LangGraph cyclic workflow."""
    pdf_path: str
    num_insights: int
    pdf_images: List[str]
    draft_insights: List[MarketingInsightItem]
    final_insights: List[MarketingInsightItem]
    iteration: int

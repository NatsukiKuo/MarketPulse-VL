import argparse
import asyncio
import os
import sys
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

# Ensure backend package imports work from project root
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "backend"))

from backend.app.agent.graph import app as agent_app

console = Console()

STAGE_DESCRIPTIONS = {
    "parse_pdf": "[1/5] 正在将营销报告 PDF 光栅化为高清图像...",
    "generate": "[2/5] Qwen2.5-VL (Marketing LoRA) 正在提取视觉 KPI 与归因...",
    "verify": "[3/5] 正在执行 SymPy 算式验算与零幻觉视觉溯源审查...",
    "revise": "[4/5] 触发 Self-Reflexion 闭环，正在定向修订洞察...",
    "finalize": "[5/5] 正在通过 disable_adapter() 热切换基座润色为简体中文...",
}


def export_markdown(pdf_path: str, insights: list, save_path: str) -> None:
    lines = [
        "# MarketPulse-VL 营销审计报告",
        f"- **输入文件**：`{os.path.basename(pdf_path)}`",
        f"- **洞察总数**：{len(insights)}",
        "",
    ]
    for idx, item in enumerate(insights, 1):
        math_v = item.get("math_verification", {})
        math_tag = "通过" if math_v.get("valid", True) else "存在误差"
        lines.extend([
            f"## {idx}. [{item.get('priority', 'P1_HIGH')}] {item.get('topic', 'N/A')}",
            f"- **渠道 / 板块**：{item.get('channel', 'N/A')}",
            f"- **SymPy 算式验算**：{math_tag}",
            f"- **核心指标与算式**：`{item.get('extracted_metrics', 'N/A')}`",
            f"- **根因归因诊断**：{item.get('attribution_analysis', 'N/A')}",
            f"- **量化行动计划**：{item.get('action_recommendation', 'N/A')}",
            "",
        ])
    Path(save_path).write_text("\n".join(lines), encoding="utf-8")


async def run_cli(pdf_path: str, num_insights: int = 3, save_md: str = "") -> None:
    if not os.path.exists(pdf_path):
        console.print(f"[bold red]错误：找不到 PDF 文件 {pdf_path}[/bold red]")
        sys.exit(1)

    console.print(
        Panel.fit(
            f"[bold cyan]MarketPulse-VL 命令行审计模式[/bold cyan]\n"
            f"输入报告: [bold]{pdf_path}[/bold]  |  分析页数: [bold]{num_insights}[/bold]",
            border_style="blue",
        )
    )

    inputs = {"pdf_path": pdf_path, "num_insights": num_insights}
    insights = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        task_id = progress.add_task(description="正在初始化 LangGraph 多模态工作流...", total=None)

        async for event in agent_app.astream_events(inputs, version="v2"):
            kind = event.get("event")
            name = event.get("name", "")
            if kind == "on_chain_start" and name in STAGE_DESCRIPTIONS:
                progress.update(task_id, description=STAGE_DESCRIPTIONS[name])
            elif kind == "on_chain_end" and name == "finalize":
                output = event.get("data", {}).get("output", {})
                insights = output.get("final_insights", [])

    if not insights:
        console.print("[yellow]未提取到有效营销洞察，请检查 PDF 内容或模型路径。[/yellow]")
        return

    console.print(f"\n[bold green]审计完成！共生成 {len(insights)} 条高管营销洞察：[/bold green]\n")

    for idx, item in enumerate(insights, 1):
        priority = str(item.get("priority", "P1_HIGH"))
        p_color = "red" if "P0" in priority else "yellow" if "P1" in priority else "green"

        math_v = item.get("math_verification", {})
        math_ok = math_v.get("valid", True)
        math_badge = "[bold green]SymPy 验算通过[/bold green]" if math_ok else "[bold yellow]算式待复核[/bold yellow]"

        body = (
            f"[bold]{idx}. {item.get('topic', 'N/A')}[/bold]\n"
            f"优先级: [{p_color}]{priority}[/{p_color}]  |  "
            f"渠道: [cyan]{item.get('channel', 'N/A')}[/cyan]  |  "
            f"{math_badge}\n\n"
            f"[bold magenta]核心指标与算式：[/bold magenta]\n{item.get('extracted_metrics', 'N/A')}\n\n"
            f"[bold blue]根因归因诊断：[/bold blue]\n{item.get('attribution_analysis', 'N/A')}\n\n"
            f"[bold green]量化优化与行动计划：[/bold green]\n{item.get('action_recommendation', 'N/A')}"
        )
        console.print(Panel(body, border_style="cyan", expand=True))
        console.print()

    if save_md:
        export_markdown(pdf_path, insights, save_md)
        console.print(f"[bold green]已将完整审计报告导出至：{save_md}[/bold green]")


def main():
    parser = argparse.ArgumentParser(description="MarketPulse-VL Multimodal Marketing Audit CLI")
    parser.add_argument("pdf_path", help="待审计的营销报告 PDF 路径")
    parser.add_argument("--pages", type=int, default=1, help="分析前 N 页（默认: 1）")
    parser.add_argument("--save", type=str, default="", help="可选：将结果导出为 Markdown 文件路径")
    args = parser.parse_args()

    asyncio.run(run_cli(args.pdf_path, args.pages, args.save))


if __name__ == "__main__":
    main()
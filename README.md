# MarketPulse-VL：基于多模态大模型与自反思 Agent 的营销报表洞察与归因系统

**MarketPulse-VL** 是一个面向互联网增长与商业分析场景的端到端多模态智能体系统。系统直接读取包含复杂双轴柱线图、转化漏斗与财务表格的营销结案报告 PDF，依托 **Qwen2.5-VL-7B + 垂域营销 LoRA**、**LangGraph 有向循环图（Self-Reflexion）** 与 **SymPy 神经符号算式验算引擎**，自动完成 KPI 提取、零幻觉视觉溯源、根因归因诊断与量化行动建议输出，并通过 **FastAPI SSE 实时流 + React 高管看板** 呈现完整审计过程。

---

## 核心功能与技术亮点

- **端到端视觉文档理解（Visual Document Understanding）**：通过 `pdf2image`（180 DPI）光栅化营销 PDF 页面，直接送入支持动态分辨率（`256×28²`–`1280×28²`）与 2D-RoPE 的 `Qwen2.5-VL-7B`，完整保留双轴图表与漏斗拓扑结构，避免传统 OCR 切块的级联误差。
- **LangGraph 多 Agent 自反思闭环（DCG）**：构建 `parse_pdf → generate → verify → revise → finalize` 有向循环图；内置单条增量跳过、三层 JSON 容错解析与最大迭代熔断（`MAX_ITERATIONS=3`）。
- **SymPy 神经符号防幻觉双重护栏**：
  - **算术确定性核验**：自动提取模型输出的 ROAS、CAC、CTR、CVR 等式，调用 `SymPy` 在 1.5% 财务四舍五入容差内校验，算错即硬拦截打回修订。
  - **Zero-Fabrication 视觉溯源**：Verifier 节点对照原图逐项审查 `hallucinated_numbers`，严禁模型编造原图不存在的投放指标。
- **PEFT `disable_adapter()` 零额外显存中文润色**：核心推理节点挂载英文营销 LoRA（`r=8, alpha=16`，覆盖 `q/k/v/o` 投影层，仅占总参数 **0.0608%**）保持最高分析精度；进入 `finalize` 节点后动态禁用 LoRA 热切换回原生 `Qwen2.5-VL-7B` 基座完成地道简体中文润色，零额外显存开销。
- **严苛领域过滤与知识蒸馏微调流水线**：设计整词正则商业白名单 + 公共政策/医疗黑名单（ChartQA 精筛保留率 **16.8%**），经多线程并发 API 合成 **1,492 条** 高纯度商业营销 SFT 数据集。
- **SSE 实时流式全栈看板**：后端基于 FastAPI `astream_events(version="v2")` 推送真实节点进度，前端提供**营销审计看板、渠道行业基准、本地历史审计记录（`localStorage`）与模型配置**四大可切换视图，支持一键导出 Markdown 报告。

---

## 系统架构与工作流

```mermaid
graph TD
    Start["上传营销报告 PDF"] --> Parse["Node 1: parse_pdf (pdf2image 180 DPI)"]
    Parse --> Gen["Node 2: generate (Qwen2.5-VL + Marketing LoRA)"]
    Gen --> Ver["Node 3: verify (SymPy 算式验算 + 视觉防幻觉审查)"]
    Ver -->|"通过或达到最大轮数 (iter >= 3)"| Fin["Node 5: finalize (disable_adapter 基座中文润色)"]
    Ver -->|"驳回 (算式误差或发现编造数字)"| Rev["Node 4: revise (结合原图与反馈定向修订)"]
    Rev --> Ver
    Fin --> End["SSE 流式推送至 React 看板 / 导出 Markdown"]
```

---

## 项目目录结构

```text
MarketPulse-VL/
├── backend/
│   └── app/
│       ├── main.py                      # FastAPI 服务入口（/upload, /analyze, /analyze/stream SSE）
│       └── agent/
│           ├── state.py                 # LangGraph 全局状态与营销洞察 Schema 定义
│           ├── tools.py                 # 单例 Qwen2.5-VL 加载、disable_adapter 中文润色、SymPy 验算
│           └── graph.py                 # Generate -> Verify -> Revise -> Finalize 循环图编排
├── frontend/
│   ├── src/
│   │   ├── App.tsx                      # React 4 视图高管看板（SSE 实时进度 + localStorage 历史）
│   │   ├── index.css                    # Tailwind CSS v4 入口 (@import "tailwindcss";)
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts                   # /api -> http://localhost:8000 反向代理配置
├── train/
│   └── train_marketing.py               # Qwen2.5-VL-7B LoRA 微调脚本（BF16 + 梯度检查点）
├── utils/
│   └── utils.py                         # 多模态 ChatML collate_func（视觉 Token 与 Prompt -100 掩码）
├── eval/
│   └── eval_marketing.py                # 0–9 分三维量规 LLM-as-a-Judge 自动化消融评测
├── results/
│   └── marketpulse-qwen25vl-lora/       # 微调完成的 Marketing LoRA 权重（可直接挂载推理）
├── generate_sft_data_marketing.py       # 多线程并发 + 严格领域过滤 SFT 数据合成脚本
├── merge_sft_datasets.py                # 多源 Parquet 校验、去重与合并脚本
└── requirements.txt                     # Python 依赖清单
```

---

## 快速开始：如何在你的电脑/服务器上运行本项目

### 1. 环境前置要求

| 组件 | 最低要求 | 说明 |
| :--- | :--- | :--- |
| **操作系统** | Ubuntu 22.04 / Linux（推荐）或 Windows + WSL2 | 需安装 `poppler-utils` 支持 PDF 转图像 |
| **GPU 显存** | NVIDIA GPU ≥ 24 GB（推荐 48 GB，支持 BF16） | 7B BF16 推理约占 16–18 GB，LoRA 微调约占 22–26 GB |
| **Python / Node** | Python 3.10+、CUDA 12.x、Node.js 18+ | 推荐基于 `PyTorch 2.6.0 + CUDA 12.4` 环境运行 |

### 2. 克隆代码仓库

```bash
git clone https://github.com/NatsukiKuo/MarketPulse-VL.git
cd MarketPulse-VL
```

### 3. 安装系统工具与 Python 依赖

```bash
# 1. 安装 poppler-utils（Ubuntu / Debian；macOS 请使用 brew install poppler）
sudo apt-get update && sudo apt-get install -y poppler-utils

# 2. 建议先创建或激活 Python 3.10 环境（如已预装 PyTorch 2.6+cu124 可跳过安装 torch）
python3 -c "import torch; print(f'torch=={torch.__version__}')" > /tmp/constraints.txt
grep -Ev "^(torch|sympy)==" requirements.txt | xargs pip install -c /tmp/constraints.txt

# 若镜像内置 NumPy 2.x，请确保 pandas >= 2.2.2 避免二进制不兼容：
pip install --upgrade "pandas>=2.2.2"
```

### 4. 下载基座模型权重

仓库中 `results/marketpulse-qwen25vl-lora/` 已包含微调好的营销 LoRA 权重，你只需下载开源基座模型 **Qwen2.5-VL-7B-Instruct**（约 15 GB）：

```bash
mkdir -p models

# 方式 A（国内服务器推荐，ModelScope 高速下载）：
pip install modelscope
modelscope download --model Qwen/Qwen2.5-VL-7B-Instruct --local_dir models/qwen2.5vl

# 方式 B（HuggingFace 官方源）：
# huggingface-cli download Qwen/Qwen2.5-VL-7B-Instruct --local-dir models/qwen2.5vl
```

### 5. 启动 FastAPI 后端与 React 营销看板

**终端 1：启动 FastAPI 后端（监听 8000 端口）**

```bash
export QWEN_VL_MODEL_PATH="$(pwd)/models/qwen2.5vl"
export MARKETING_LORA_PATH="$(pwd)/results/marketpulse-qwen25vl-lora"
export PYTHONPATH="$PYTHONPATH:$(pwd)/backend"

uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

验证后端健康状态：运行 `curl http://127.0.0.1:8000/health`，返回 `{"status":"ok","service":"MarketPulse-VL"}` 即启动成功。

**终端 2：启动 React 前端看板（监听 5173 端口）**

```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

打开浏览器访问 **`http://localhost:5173`**，拖拽上传任意营销报告 PDF，点击 **确认上传 → 启动实时审计** 即可查看实时 SSE 节点流与简体中文高管洞察卡片。

---

## 进阶复现：数据合成、LoRA 微调与消融评测（可选）

如果你希望从零复现数据合成、模型微调与跨家族裁判评测，请先配置 OpenAI 兼容 API Key（例如阿里云百炼 `DASHSCOPE_API_KEY`）：

```bash
# 1. 多源商业图表领域过滤与数据合成（零本地显存）
export HF_ENDPOINT="https://hf-mirror.com"
export DASHSCOPE_API_KEY="your_api_key_here"
export TEACHER_MODEL="qwen3-vl-plus"
export REFINE_MODEL="qwen-plus"

python3 generate_sft_data_marketing.py --preset formal_data --workers 8
python3 merge_sft_datasets.py --mode formal_data

# 2. 启动 Qwen2.5-VL-7B LoRA 参数高效微调
export QWEN_VL_MODEL_PATH="$(pwd)/models/qwen2.5vl"
export MARKETING_SFT_DATA="data/sft_formal_data.parquet"
export MARKETING_LORA_OUT="results/marketpulse-qwen25vl-lora"
export WANDB_MODE=offline

python3 train/train_marketing.py

# 3. 跨家族强裁判（0–9 分三维量规）端到端消融评测
python3 eval/eval_marketing.py \
  --pdf_path data/eval_marketing_report.pdf \
  --num_insights 5 \
  --judge_model deepseek-v4-pro
```

---

## 开源协议与致谢

本项目基于 [Qwen2.5-VL](https://www.google.com/search?q=https%3A%2F%2Fhuggingface.co%2FQwen%2FQwen2.5-VL-7B-Instruct)、[LangGraph](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Flangchain-ai%2Flanggraph)、[PEFT](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fhuggingface%2Fpeft) 与 [TRL](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fhuggingface%2Ftrl) 构建，微调底池数据来自开源图表数据集 [ChartQA](https://www.google.com/search?q=https%3A%2F%2Fhuggingface.co%2Fdatasets%2FHuggingFaceM4%2FChartQA)、[InfoVQA](https://www.google.com/search?q=https%3A%2F%2Fhuggingface.co%2Fdatasets%2FAhren09%2FInfoVQA) 与 [DocumentVQA](https://www.google.com/search?q=https%3A%2F%2Fhuggingface.co%2Fdatasets%2FHuggingFaceM4%2FDocumentVQA)。仅供学习研究与技术演示使用。

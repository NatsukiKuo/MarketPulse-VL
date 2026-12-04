# MarketPulse-VL：基于多模态大模型与自反思 Agent 的营销报表洞察与归因系统

**MarketPulse-VL** 是一个面向互联网增长与商业分析场景的端到端多模态智能体系统。系统直接读取包含复杂双轴柱线图、转化漏斗与财务表格的营销结案报告 PDF，依托 **Qwen2.5-VL-7B + 垂域营销 LoRA**、**LangGraph 有向循环图（Self-Reflexion）** 与 **SymPy 神经符号算式验算引擎**，自动完成 KPI 提取、零幻觉视觉溯源、根因归因诊断与量化行动建议输出，支持 **Windows 双击/拖拽零命令行运行**、**Linux/Mac 终端一键 CLI 运行** 以及 **FastAPI SSE + React 高管网页看板** 三种使用方式。

---

## 核心功能与技术亮点

- **端到端视觉文档理解（Visual Document Understanding）**：通过 `pdf2image`（180 DPI）光栅化营销 PDF 页面，直接送入支持动态分辨率（`256×28²`–`1280×28²`）与 2D-RoPE 的 `Qwen2.5-VL-7B`，完整保留双轴图表与漏斗拓扑结构，避免传统 OCR 切块的级联误差。
- **LangGraph 多 Agent 自反思闭环（DCG）**：构建 `parse_pdf → generate → verify → revise → finalize` 有向循环图；内置单条增量跳过、三层 JSON 容错解析与最大迭代熔断（`MAX_ITERATIONS=3`）。
- **SymPy 神经符号防幻觉双重护栏**：
  - **算术确定性核验**：自动提取模型输出的 ROAS、CAC、CTR、CVR 等式，调用 `SymPy` 在 1.5% 财务四舍五入容差内校验，算错即硬拦截打回修订。
  - **Zero-Fabrication 视觉溯源**：Verifier 节点对照原图逐项审查 `hallucinated_numbers`，严禁模型编造原图不存在的投放指标。
- **PEFT `disable_adapter()` 零额外显存中文润色**：核心推理节点挂载英文营销 LoRA（`r=8, alpha=16`，覆盖 `q/k/v/o` 投影层，仅占总参数 **0.0608%**）保持最高分析精度；进入 `finalize` 节点后动态禁用 LoRA 热切换回原生 `Qwen2.5-VL-7B` 基座完成地道简体中文润色，零额外显存开销。
- **严苛领域过滤与知识蒸馏微调流水线**：设计整词正则商业白名单 + 公共政策/医疗黑名单（ChartQA 精筛保留率 **16.8%**），经多线程并发 API 合成 **1,492 条** 高纯度商业营销 SFT 数据集。
- **跨平台全栈交互体验**：后端基于 FastAPI `astream_events(version="v2")` 推送真实节点进度，前端提供**营销审计看板、渠道行业基准、本地历史审计记录（`localStorage`）与模型配置**四大可切换视图，支持一键导出 Markdown 报告。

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
    Fin --> End["终端/Markdown 报告导出 或 SSE 流式推送至 React 看板"]
```

---

## 项目目录结构

```text
MarketPulse-VL/
├── start_marketpulse.bat                # Windows 双击/拖拽零命令行启动器
├── run.sh                               # Linux / macOS 一键启动脚本（CLI 模式 / Web 模式）
├── cli_marketing.py                     # 纯命令行实时流式审计与 Markdown 报告导出入口
├── backend/
│   └── app/
│       ├── main.py                      # FastAPI 服务入口（/upload, /analyze, /analyze/stream SSE）
│       └── agent/
│           ├── state.py                 # LangGraph 全局状态与营销洞察 Schema 定义
│           ├── tools.py                 # 单例 Qwen2.5-VL 加载、disable_adapter 中文润色、SymPy 验算
│           └── graph.py                 # Generate -> Verify -> Revise -> Finalize 循环图编排
├── frontend/
│   ├── src/
│   │   ├── App.tsx                      # React 4 视图中文高管看板（SSE 实时进度 + localStorage 历史）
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

## 硬件与显卡需求说明（运行前必读）

| 使用场景 | NVIDIA 显卡显存要求 | 系统内存与磁盘 | 说明 |
| :--- | :--- | :--- | :--- |
| **本地推理审计（CLI / Web）** | **≥ 24 GB VRAM**（如 RTX 3090 / 4090 / 48G RTX40 / A100） | 内存 ≥ 32 GB，可用磁盘 ≥ 30 GB | `Qwen2.5-VL-7B`（BF16）+ LoRA 推理约占 **16–18 GB** 显存，需支持 CUDA 12.x |
| **本地 LoRA 微调训练** | **≥ 24 GB VRAM**（强烈推荐 **48 GB** 单卡） | 内存 ≥ 64 GB，可用磁盘 ≥ 60 GB | 开启 BF16 + 非重入式梯度检查点后约占 **22–26 GB** 显存 |
| **无大显存 GPU 的普通电脑** | 无需本地独显 | 普通办公本即可 | 建议将本项目部署在云端 GPU 服务器（如 48G RTX40 容器实例），本地浏览器访问映射端口；或将 `tools.py` 改为调用云端视觉 API |

- **软件环境要求**：Python 3.10+、PyTorch 2.6+（CUDA 12.4）、Node.js 18+（仅 Web 模式需要）、系统级工具 **`poppler-utils`**（用于 `pdf2image` 渲染 PDF）。

---

## 快速开始：克隆并安装环境

### 1. 克隆代码仓库

```bash
git clone https://github.com/<你的GitHub用户名>/MarketPulse-VL.git
cd MarketPulse-VL
```

### 2. 安装系统工具与 Python 依赖

```bash
# 安装 poppler-utils（Ubuntu / Debian；macOS 用 brew install poppler；Windows 请下载 Poppler 并加入 PATH）
sudo apt-get update && sudo apt-get install -y poppler-utils

# 锁死已安装的 PyTorch 2.6+cu124，安装其余依赖
python3 -c "import torch; print(f'torch=={torch.__version__}')" > /tmp/constraints.txt
grep -Ev "^(torch|sympy)==" requirements.txt | xargs pip install -c /tmp/constraints.txt

# 若环境内置 NumPy 2.x，请升级 pandas 避免二进制不兼容
pip install --upgrade "pandas>=2.2.2"
```

### 3. 下载基座模型权重

仓库内 `results/marketpulse-qwen25vl-lora/` 已附带微调好的营销 LoRA 权重，只需下载开源基座模型 **Qwen2.5-VL-7B-Instruct**（约 15 GB）：

```bash
mkdir -p models

# 国内服务器推荐（ModelScope 高速源）：
pip install modelscope
modelscope download --model Qwen/Qwen2.5-VL-7B-Instruct --local_dir models/qwen2.5vl

# 或 HuggingFace 官方源：
# huggingface-cli download Qwen/Qwen2.5-VL-7B-Instruct --local_dir models/qwen2.5vl
```

---

## 两种一键运行方式（按操作系统选择）

### 方式一：Windows 零命令行双击 / 拖拽运行（`start_marketpulse.bat`）

适合配备 ≥24 GB NVIDIA 显卡的 Windows 本地工作站，**无需手动打开终端敲命令**：

1. **直接拖拽 PDF（最快捷）**：将任意营销报告 PDF 文件直接拖拽到项目根目录的 **`start_marketpulse.bat`** 图标上松手，系统会自动调用 `cli_marketing.py` 完成多模态审计、SymPy 验算与中文润色，生成同名的 `*_audit_report.md` 报告并自动弹出打开。
2. **双击打开交互菜单**：直接双击 **`start_marketpulse.bat`**：
   - 输入 **`1`**：弹出原生 Windows 文件选择框，点选任意 PDF 直接生成并打开中文 Markdown 审计报告（不启动网页）；
   - 输入 **`2`**：自动拉起 FastAPI 后端（8000 端口）与 React 看板（5173 端口），5 秒后自动弹出默认浏览器进入高管看板。

### 方式二：Linux / 云服务器 / macOS 一键脚本运行（`run.sh`）

适合在 Linux GPU 云服务器或 macOS 上运行，首次运行先赋予执行权限 `chmod +x run.sh`：

1. **纯终端 CLI 模式（无需浏览器 / `localhost`）**：
   ```bash
   # 用法：./run.sh cli <PDF路径> [分析页数] [导出Markdown路径]
   ./run.sh cli data/NovaCloud_Q3_2026_Marketing_Report.pdf 1 audit_report.md
   ```
   终端会实时展示 5 个 LangGraph 节点进度并直接打印带 SymPy 绿标的中文洞察面板，同时导出 `audit_report.md`。

2. **Web 高管看板模式（一键拉起前后端）**：
   ```bash
   ./run.sh web
   ```
   启动后访问 **`http://localhost:5173`**（或云服务器控制台映射的 5173 公网地址），拖拽上传 PDF 点击 **确认上传 → 启动实时审计** 即可体验完整 SSE 实时看板（后端 API 文档位于 `http://localhost:8000/docs`）。

---

## 进阶复现：数据合成、LoRA 微调与消融评测（可选）

若需从零复现数据蒸馏、LoRA 训练与跨家族裁判评测，请配置 OpenAI 兼容 API Key（如阿里云百炼 `DASHSCOPE_API_KEY`）：

```bash
# 1. 多源商业图表领域过滤与数据合成（零本地显存）
export HF_ENDPOINT="https://hf-mirror.com"
export DASHSCOPE_API_KEY="your_api_key_here"
export TEACHER_MODEL="qwen3-vl-plus"
export REFINE_MODEL="qwen-plus"

python3 generate_sft_data_marketing.py --preset formal_data --workers 8
python3 merge_sft_datasets.py --mode formal_data

# 2. 启动 Qwen2.5-VL-7B LoRA 参数高效微调（48G 单卡约 30–40 分钟）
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
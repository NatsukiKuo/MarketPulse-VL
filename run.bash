#!/bin/bash
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

show_help() {
    echo "MarketPulse-VL: Multimodal Marketing Analytics Agent"
    echo "Usage:"
    echo "  ./run.sh cli <pdf_path> [pages] [output.md]   Run directly in terminal (no browser needed)"
    echo "  ./run.sh web                                  Start FastAPI Backend + React Dashboard"
    echo "  ./run.sh help                                 Show this help message"
    echo ""
    echo "Examples:"
    echo "  ./run.sh cli data/NovaCloud_Q3_2026_Marketing_Report.pdf 1 report.md"
    echo "  ./run.sh web"
}

# Activate conda environment if available
if command -v conda >/dev/null 2>&1; then
    eval "$(conda shell.bash hook 2>/dev/null)" || true
    if conda env list | awk '{print $1}' | grep -q "^py310$"; then
        conda activate py310 || true
    elif conda env list | awk '{print $1}' | grep -q "^auto_question$"; then
        conda activate auto_question || true
    fi
fi

# Default model & LoRA paths (can be overridden by external env vars)
export QWEN_VL_MODEL_PATH="${QWEN_VL_MODEL_PATH:-${PROJECT_DIR}/models/qwen2.5vl}"
export MARKETING_LORA_PATH="${MARKETING_LORA_PATH:-${PROJECT_DIR}/results/marketpulse-qwen25vl-lora}"
export PYTHONPATH="${PYTHONPATH}:${PROJECT_DIR}/backend"

MODE="${1:-cli}"

if [ "$MODE" = "help" ] || [ "$MODE" = "-h" ] || [ "$MODE" = "--help" ]; then
    show_help
    exit 0
fi

# ==============================================================================
# Mode 1: Pure CLI Mode (No localhost / No browser required)
# ==============================================================================
if [ "$MODE" = "cli" ]; then
    PDF_PATH="$2"
    PAGES="${3:-1}"
    SAVE_MD="${4:-}"

    if [ -z "$PDF_PATH" ]; then
        echo "Error: 请提供营销报告 PDF 路径。"
        show_help
        exit 1
    fi

    echo "=== Starting MarketPulse-VL (CLI Mode) ==="
    echo "Base Model : ${QWEN_VL_MODEL_PATH}"
    echo "LoRA Path  : ${MARKETING_LORA_PATH}"

    if [ -n "$SAVE_MD" ]; then
        python3 "${PROJECT_DIR}/cli_marketing.py" "$PDF_PATH" --pages "$PAGES" --save "$SAVE_MD"
    else
        python3 "${PROJECT_DIR}/cli_marketing.py" "$PDF_PATH" --pages "$PAGES"
    fi
    exit 0
fi

# ==============================================================================
# Mode 2: Web Dashboard Mode (FastAPI + React)
# ==============================================================================
if [ "$MODE" = "web" ]; then
    cleanup() {
        echo "Stopping MarketPulse-VL services..."
        if [ -n "$BACKEND_PID" ]; then kill "$BACKEND_PID" 2>/dev/null || true; fi
        if [ -n "$FRONTEND_PID" ]; then kill "$FRONTEND_PID" 2>/dev/null || true; fi
        exit 0
    }
    trap cleanup SIGINT SIGTERM

    echo "=== Starting FastAPI Backend (port 8000) ==="
    uvicorn app.main:app --app-dir "${PROJECT_DIR}/backend" --host 0.0.0.0 --port 8000 &
    BACKEND_PID=$!

    echo "=== Starting React Dashboard (port 5173) ==="
    cd "${PROJECT_DIR}/frontend"
    if [ ! -d "node_modules" ]; then
        npm install
    fi
    npm run dev -- --host 0.0.0.0 --port 5173 &
    FRONTEND_PID=$!

    echo "MarketPulse-VL is running!"
    echo "Backend API : http://localhost:8000/docs"
    echo "Web UI      : http://localhost:5173"
    wait
    exit 0
fi

echo "Unknown mode: $MODE"
show_help
exit 1
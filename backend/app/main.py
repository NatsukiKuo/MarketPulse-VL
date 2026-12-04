import json
import shutil
from pathlib import Path
from typing import List
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.agent.graph import app as agent_app

app = FastAPI(title="MarketPulse-VL: Multimodal Marketing Analytics Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


class AnalyzeRequest(BaseModel):
    pdf_path: str
    num_insights: int = 3


class AnalyzeResponse(BaseModel):
    insights: List[dict]


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "MarketPulse-VL"}


@app.post("/upload")
async def upload_report(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF marketing reports are allowed.")
    file_path = UPLOAD_DIR / file.filename
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"filename": file.filename, "path": str(file_path)}


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze_report(request: AnalyzeRequest):
    try:
        inputs = {"pdf_path": request.pdf_path, "num_insights": request.num_insights}
        result = await agent_app.ainvoke(inputs)
        insights = result.get("final_insights", result.get("draft_insights", []))
        return {"insights": insights}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/analyze/stream")
async def analyze_report_stream(request: AnalyzeRequest):
    """Real-time Server-Sent Events (SSE) endpoint streaming LangGraph node progress."""
    async def event_generator():
        inputs = {"pdf_path": request.pdf_path, "num_insights": request.num_insights}
        async for event in agent_app.astream_events(inputs, version="v2"):
            kind = event.get("event")
            name = event.get("name", "")
            if kind == "on_chain_start" and name in {"parse_pdf", "generate", "verify", "revise", "finalize"}:
                yield f"data: {json.dumps({'stage': name, 'status': 'running'})}\n\n"
            elif kind == "on_chain_end" and name == "finalize":
                output = event.get("data", {}).get("output", {})
                yield f"data: {json.dumps({'stage': 'complete', 'insights': output.get('final_insights', [])})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

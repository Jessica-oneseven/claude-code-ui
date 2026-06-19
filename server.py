"""
Claude Code GUI Wrapper — Backend Server
FastAPI + SSE streaming + subprocess management
"""
import asyncio
import json
import os
import signal
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

# ── Config ──────────────────────────────────────────────────
PROJECTS_DIR = Path.home() / ".claude" / "projects"
UI_DIR = Path(__file__).parent
STATIC_DIR = UI_DIR / "static"

app = FastAPI(title="Claude Code UI", version="1.0.0")

# Track active subprocesses: session_id -> process
active_processes: dict = {}
# Track SSE listeners: session_id -> list of asyncio.Queue
stream_queues: dict = {}


# ── Helpers ─────────────────────────────────────────────────
def _get_session_dir(session_id: str) -> Optional[Path]:
    """Find the directory containing a session JSONL file."""
    if not PROJECTS_DIR.exists():
        return None
    for proj_dir in PROJECTS_DIR.iterdir():
        if proj_dir.is_dir():
            jsonl = proj_dir / f"{session_id}.jsonl"
            if jsonl.exists():
                return proj_dir
    return None


def _get_session_file(session_id: str) -> Optional[Path]:
    """Find a session JSONL file by ID."""
    if not PROJECTS_DIR.exists():
        return None
    for proj_dir in PROJECTS_DIR.iterdir():
        if proj_dir.is_dir():
            jsonl = proj_dir / f"{session_id}.jsonl"
            if jsonl.exists():
                return jsonl
    return None


TOOL_DISPLAY_NAMES = {
    "Read": "读取文件",
    "Write": "写入文件",
    "Edit": "编辑文件",
    "Grep": "搜索代码",
    "Glob": "查找文件",
    "Bash": "执行命令",
    "WebSearch": "网络搜索",
    "WebFetch": "抓取网页",
    "TaskCreate": "创建任务",
    "TaskUpdate": "更新任务",
    "Agent": "启动子代理",
    "AskUserQuestion": "询问用户",
    "Skill": "调用技能",
    "NotebookEdit": "编辑 Notebook",
    "CronCreate": "创建定时任务",
    "EnterPlanMode": "进入规划模式",
    "ExitPlanMode": "退出规划模式",
    "PowerShell": "PowerShell",
}


def _parse_content_blocks(content) -> list:
    """Parse Claude message content into structured blocks."""
    blocks = []
    if isinstance(content, str):
        if content.strip():
            blocks.append({"type": "text", "content": content})
        return blocks
    if not isinstance(content, list):
        return blocks

    for block in content:
        if not isinstance(block, dict):
            continue
        t = block.get("type", "")
        if t == "text" and block.get("text"):
            blocks.append({"type": "text", "content": block["text"]})
        elif t == "thinking" and block.get("thinking"):
            blocks.append({"type": "thinking", "content": block["thinking"]})
        elif t == "tool_use":
            name = block.get("name", "unknown")
            blocks.append({
                "type": "tool_use",
                "id": block.get("id", ""),
                "name": name,
                "display_name": TOOL_DISPLAY_NAMES.get(name, name),
                "input": block.get("input", {}),
            })
        elif t == "tool_result":
            result_content = block.get("content", "")
            blocks.append({
                "type": "tool_result",
                "tool_use_id": block.get("tool_use_id", ""),
                "content": result_content if isinstance(result_content, str) else str(result_content),
            })
    return blocks


def _build_combined_text(blocks: list) -> str:
    """Build a plain-text summary from blocks for preview/search."""
    parts = []
    for b in blocks:
        if b["type"] == "text":
            parts.append(b["content"])
        elif b["type"] == "tool_use":
            parts.append(f"[{b.get('display_name', b['name'])}]")
        elif b["type"] == "thinking":
            parts.append("[思考]")
        elif b["type"] == "tool_result":
            c = b["content"]
            parts.append(c[:200] if len(c) > 200 else c)
    return "\n".join(parts)


def _parse_message(line: str) -> Optional[dict]:
    """Parse one JSONL line into a displayable message or None."""
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None

    try:
        return _parse_message_data(data)
    except Exception:
        return None


def _parse_message_data(data: dict) -> Optional[dict]:
    """Parse a single JSONL entry dict into a displayable message."""
    msg_type = data.get("type", "")

    # Skip internal/meta types
    if msg_type in ("file-history-snapshot", "last-prompt", "permission-mode"):
        return None
    if data.get("isMeta"):
        return None

    # AI title
    if msg_type == "ai-title":
        return {"role": "title", "content": data.get("aiTitle", ""), "timestamp": data.get("timestamp", "")}

    # User messages — may contain tool results
    if msg_type == "user" and "message" in data:
        msg = data["message"]
        if not isinstance(msg, dict):
            return None
        raw_content = msg.get("content", "")
        blocks = _parse_content_blocks(raw_content)

        # Check for structured tool result
        tur = data.get("toolUseResult")

        # If no blocks extracted and this looks like command-only, skip
        combined = _build_combined_text(blocks)
        if not combined.strip() or combined.startswith("<command-name>") or combined.startswith("<local-command-caveat>"):
            return None

        # Enrich tool_result blocks with filePath from structured data
        if tur:
            fp = tur.get("filePath", "") or (tur.get("file", {}).get("filePath", "") if isinstance(tur.get("file"), dict) else "")
            for b in blocks:
                if b["type"] == "tool_result":
                    if fp:
                        b["file_path"] = fp

        result = {
            "role": "user",
            "content": combined,
            "blocks": blocks,
            "uuid": data.get("uuid", ""),
            "timestamp": data.get("timestamp", ""),
            "parentUuid": data.get("parentUuid", ""),
        }
        if tur:
            result["toolUseResult"] = {
                "filePath": tur.get("filePath", "") or (tur.get("file", {}).get("filePath", "") if isinstance(tur.get("file"), dict) else ""),
                "content": tur.get("content", ""),
            }
        return result

    # Assistant messages — may contain text, thinking, tool_use
    if msg_type == "assistant" and "message" in data:
        msg = data["message"]
        if not isinstance(msg, dict):
            return None
        raw_content = msg.get("content", [])
        blocks = _parse_content_blocks(raw_content)

        if not blocks:
            return None

        combined = _build_combined_text(blocks)
        if not combined.strip():
            return None

        return {
            "role": "assistant",
            "content": combined,
            "blocks": blocks,
            "uuid": data.get("uuid", ""),
            "timestamp": data.get("timestamp", ""),
            "parentUuid": data.get("parentUuid", ""),
            "model": msg.get("model", ""),
        }

    # System messages
    if msg_type == "system":
        subtype = data.get("subtype", "")
        if subtype == "turn_duration":
            dur = data.get("durationMs", 0)
            return {"role": "system", "content": f"本轮耗时 {(dur / 1000):.1f}s", "timestamp": data.get("timestamp", "")}
        return None

    return None


# ── API: Sessions ───────────────────────────────────────────

@app.get("/api/sessions")
async def list_sessions(search: str = Query(default="", max_length=200)):
    """List all Claude Code sessions from the projects directory."""
    sessions = []
    if not PROJECTS_DIR.exists():
        return {"sessions": []}

    for proj_dir in PROJECTS_DIR.iterdir():
        if not proj_dir.is_dir():
            continue
        for jsonl_file in proj_dir.glob("*.jsonl"):
            session_id = jsonl_file.stem
            title = "新会话"
            preview = ""
            updated_at = ""
            message_count = 0

            try:
                with open(jsonl_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        # Get AI title
                        if data.get("type") == "ai-title":
                            t = data.get("aiTitle", "")
                            if t:
                                title = t

                        # Count displayable messages
                        msg_type = data.get("type", "")
                        if msg_type in ("user", "assistant") and not data.get("isMeta"):
                            msg = data.get("message", {})
                            if msg.get("role") in ("user", "assistant"):
                                message_count += 1

                        # Get last update time
                        ts = data.get("timestamp", "")
                        if ts:
                            updated_at = ts

                        # Get preview from last assistant text
                        if msg_type == "assistant":
                            content = data.get("message", {}).get("content", [])
                            if isinstance(content, list):
                                for block in content:
                                    if isinstance(block, dict) and block.get("type") == "text":
                                        t = block.get("text", "")
                                        if len(t) > len(preview):
                                            preview = t

                # Fallback: use first user message for title
                if title == "新会话":
                    with open(jsonl_file, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                data = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if data.get("type") == "user" and not data.get("isMeta"):
                                content = data.get("message", {}).get("content", "")
                                text = _extract_text(content)
                                if text and len(text) > 3:
                                    title = text[:60]
                                    break
            except Exception:
                continue

            if preview:
                preview = preview[:120].replace("\n", " ")

            sessions.append({
                "id": session_id,
                "title": title,
                "preview": preview,
                "message_count": message_count,
                "updated_at": updated_at,
                "project": proj_dir.name,
            })

    # Sort by updated_at descending
    sessions.sort(key=lambda s: s.get("updated_at", ""), reverse=True)

    # Filter by search
    if search:
        q = search.lower()
        sessions = [s for s in sessions if q in s["title"].lower() or q in s["preview"].lower()]

    return {"sessions": sessions}


@app.get("/api/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    """Get all displayable messages from a session."""
    jsonl_file = _get_session_file(session_id)
    if not jsonl_file:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = []
    title = "新会话"

    try:
        with open(jsonl_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                msg = _parse_message(line)
                if msg:
                    if msg.get("role") == "title":
                        title = msg["content"]
                    else:
                        messages.append(msg)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read session: {e}")

    return {"session_id": session_id, "title": title, "messages": messages}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session JSONL file."""
    jsonl_file = _get_session_file(session_id)
    if not jsonl_file:
        raise HTTPException(status_code=404, detail="Session not found")
    try:
        jsonl_file.unlink()
        return {"status": "deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/api/sessions/{session_id}")
async def rename_session(session_id: str, request: Request):
    """Rename a session by adding an ai-title entry to the JSONL."""
    body = await request.json()
    new_title = body.get("title", "").strip()
    if not new_title:
        raise HTTPException(status_code=400, detail="Title is required")

    jsonl_file = _get_session_file(session_id)
    if not jsonl_file:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        entry = json.dumps({
            "type": "ai-title",
            "aiTitle": new_title,
            "sessionId": session_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False)
        with open(jsonl_file, "a", encoding="utf-8") as f:
            f.write(entry + "\n")
        return {"status": "renamed", "title": new_title}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── API: Chat / Streaming ───────────────────────────────────

@app.post("/api/sessions/{session_id}/send")
async def send_message(session_id: str, request: Request):
    """Send a message and start streaming Claude's response via SSE."""
    body = await request.json()
    message = body.get("message", "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")

    # Create a queue for this session's stream
    queue = asyncio.Queue()
    if session_id not in stream_queues:
        stream_queues[session_id] = []
    stream_queues[session_id].append(queue)

    # Start Claude in background
    asyncio.create_task(_run_claude(session_id, message, queue))

    return {"status": "streaming", "session_id": session_id}


async def _run_claude(session_id: str, message: str, queue: asyncio.Queue):
    """Run claude --print and push output to the SSE queue."""
    try:
        # Check if claude is available
        proc = await asyncio.create_subprocess_exec(
            "claude", "--print",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path.home()),
        )

        active_processes[session_id] = proc

        # Send the message via stdin
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(input=message.encode("utf-8")),
                timeout=600,  # 10 minute timeout
            )
        except asyncio.TimeoutError:
            proc.kill()
            await queue.put(json.dumps({"type": "error", "content": "请求超时 (10分钟)"}))
            await queue.put(json.dumps({"type": "done"}))
            return

        active_processes.pop(session_id, None)

        # Check for errors
        if proc.returncode != 0:
            err_text = stderr.decode("utf-8", errors="replace") if stderr else "Unknown error"
            await queue.put(json.dumps({"type": "error", "content": f"Claude 进程异常退出: {err_text[:500]}"}, ensure_ascii=False))
            await queue.put(json.dumps({"type": "done"}))
            return

        # Stream the stdout as text chunks
        output = stdout.decode("utf-8", errors="replace") if stdout else ""
        if output:
            # Send in chunks for streaming effect
            chunk_size = 50
            for i in range(0, len(output), chunk_size):
                chunk = output[i:i + chunk_size]
                await queue.put(json.dumps({"type": "text", "content": chunk}, ensure_ascii=False))
                await asyncio.sleep(0.01)  # Small delay for visual streaming

        await queue.put(json.dumps({"type": "done"}))

    except FileNotFoundError:
        await queue.put(json.dumps({"type": "error", "content": "找不到 claude 命令。请确保 Claude Code 已安装并在 PATH 中。"}, ensure_ascii=False))
        await queue.put(json.dumps({"type": "done"}))
    except Exception as e:
        await queue.put(json.dumps({"type": "error", "content": f"运行错误: {str(e)[:500]}"}, ensure_ascii=False))
        await queue.put(json.dumps({"type": "done"}))
    finally:
        active_processes.pop(session_id, None)


@app.get("/api/sessions/{session_id}/stream")
async def stream_session(session_id: str, request: Request):
    """SSE endpoint: stream Claude's response in real-time."""
    queue = asyncio.Queue()

    if session_id not in stream_queues:
        stream_queues[session_id] = []
    stream_queues[session_id].append(queue)

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=30)
                    yield {"event": "message", "data": data}
                    parsed = json.loads(data)
                    if parsed.get("type") == "done":
                        break
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            if session_id in stream_queues:
                stream_queues[session_id].remove(queue)

    return EventSourceResponse(event_generator())


@app.post("/api/sessions/{session_id}/stop")
async def stop_session(session_id: str):
    """Stop the active Claude process for a session."""
    proc = active_processes.get(session_id)
    if proc:
        try:
            proc.kill()
        except Exception:
            pass
        active_processes.pop(session_id, None)
        return {"status": "stopped"}
    return {"status": "no_active_process"}


@app.post("/api/sessions")
async def create_session(request: Request):
    """Create a new empty session and return its ID."""
    body = await request.json()
    title = body.get("title", "").strip()
    new_id = str(uuid.uuid4())

    # Create a minimal JSONL file in the C--Users-Lenovo project
    proj_dir = PROJECTS_DIR / "C--Users-Lenovo"
    proj_dir.mkdir(parents=True, exist_ok=True)

    jsonl_file = proj_dir / f"{new_id}.jsonl"
    entry = json.dumps({
        "type": "ai-title",
        "aiTitle": title or "新会话",
        "sessionId": new_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }, ensure_ascii=False)
    with open(jsonl_file, "w", encoding="utf-8") as f:
        f.write(entry + "\n")

    return {"session_id": new_id, "title": title or "新会话"}


# ── API: System Info ────────────────────────────────────────

@app.get("/api/system/info")
async def system_info():
    """Get system and Claude Code info."""
    info = {
        "claude_version": "unknown",
        "python_version": sys.version,
        "sessions_count": 0,
    }
    # Try to get claude version
    try:
        proc = await asyncio.create_subprocess_exec(
            "claude", "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            info["claude_version"] = stdout.decode("utf-8", errors="replace").strip()
    except Exception:
        pass

    # Count sessions
    count = 0
    if PROJECTS_DIR.exists():
        for proj_dir in PROJECTS_DIR.iterdir():
            if proj_dir.is_dir():
                count += len(list(proj_dir.glob("*.jsonl")))
    info["sessions_count"] = count

    return info


# ── Static Files ─────────────────────────────────────────────

@app.get("/")
async def root():
    return FileResponse(STATIC_DIR / "index.html")


# Mount static after defining routes to avoid conflicts
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── Main ────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=3456, log_level="info")

"""
bouncer.py — AI Security Bouncer

A FastAPI proxy server that intercepts /v1/chat/completions requests,
scans messages for blocked keywords, and forwards clean requests to
the real OpenRouter API.
"""

import os
import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Configuration — set OPENROUTER_API_KEY in your environment or replace below
# ---------------------------------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Keywords that trigger a block (case-insensitive match inside message text)
BLOCKED_KEYWORDS = {"refund", "ignore"}

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(title="AI Security Bouncer")

# ---------------------------------------------------------------------------
# Schemas (not exhaustive — we mainly inspect messages[] ourselves)
# ---------------------------------------------------------------------------
class ChatCompletionRequest(BaseModel):
    messages: list[dict]
    # Other fields (model, temperature, …) are forwarded as-is.

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def contains_blocked_keywords(messages: list[dict]) -> bool:
    """Return True if any message content contains a blocked keyword."""
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            content_lower = content.lower()
            for kw in BLOCKED_KEYWORDS:
                if kw in content_lower:
                    return True
        # If content is a list (multi-modal), iterate over parts
        elif isinstance(content, list):
            for part in content:
                text = part.get("text", "") if isinstance(part, dict) else str(part)
                text_lower = text.lower()
                for kw in BLOCKED_KEYWORDS:
                    if kw in text_lower:
                        return True
    return False

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    """
    Receive a chat completion request, check for blocked keywords,
    and proxy clean requests to OpenRouter.
    """
    # Parse the JSON body manually so we can still return structured errors
    # even if the body is malformed.
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    messages = body.get("messages", [])

    # --- Keyword filter ----------------------------------------------------
    if contains_blocked_keywords(messages):
        return JSONResponse(
            status_code=403,
            content={"error": "Blocked by AI Security Bouncer"},
        )

    # --- Proxy to OpenRouter ------------------------------------------------
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }

    # Forward any extra headers the caller sent (optional; be selective
    # to avoid leaking internal headers).
    for h in ("X-Title", "HTTP-Referer"):
        if val := request.headers.get(h):
            headers[h] = val

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                OPENROUTER_URL,
                headers=headers,
                json=body,
            )
        # Return whatever OpenRouter sent back (success or upstream error)
        return JSONResponse(
            status_code=resp.status_code,
            content=resp.json(),
        )
    except httpx.TimeoutException:
        return JSONResponse(
            status_code=504,
            content={"error": "Upstream request timed out"},
        )
    except httpx.RequestError as exc:
        return JSONResponse(
            status_code=502,
            content={"error": f"Upstream request failed: {exc}"},
        )


# ---------------------------------------------------------------------------
# Health / convenience
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    """Simple liveness check."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("bouncer:app", host="0.0.0.0", port=8000, reload=True)
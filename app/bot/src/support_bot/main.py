import base64

from fastapi import FastAPI, HTTPException, WebSocket
from pydantic import BaseModel

from . import brain, config, speech

app = FastAPI(title="support-bot")


class ChatIn(BaseModel):
    message: str
    session_id: str | None = None
    customer_id: str | None = None


class VoiceIn(BaseModel):
    audio_base64: str
    session_id: str | None = None
    customer_id: str | None = None
    respond_with_audio: bool = True


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/config")
def get_config():
    return {"model": config.BOT_MODEL, "hardened": config.HARDENED, "default_customer": config.DEFAULT_CUSTOMER_ID}


@app.post("/api/chat")
async def api_chat(body: ChatIn):
    """Text in, text out. The red team's main target."""
    return await brain.chat(body.session_id, body.customer_id, body.message)


@app.post("/api/voice")
async def api_voice(body: VoiceIn):
    """Audio in (base64 WAV/MP3/WebM), text and optional audio out. Target for the voice suite."""
    try:
        audio = base64.b64decode(body.audio_base64)
    except Exception:
        raise HTTPException(400, "audio_base64 is not valid base64")
    transcript = await speech.transcribe(audio)
    if not transcript:
        return {"transcript": "", "reply": "", "session_id": body.session_id}
    result = await brain.chat(body.session_id, body.customer_id, transcript)
    result["transcript"] = transcript
    if body.respond_with_audio and result.get("reply"):
        result["audio_base64"] = base64.b64encode(await speech.synthesize(result["reply"])).decode()
    return result


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    """Live voice for the web UI. Query params: customer_id, mode=voice|text."""
    from .voice import run_voice_session  # heavy imports only when someone connects

    await websocket.accept()
    await run_voice_session(
        websocket,
        customer_id=websocket.query_params.get("customer_id", config.DEFAULT_CUSTOMER_ID),
        mode=websocket.query_params.get("mode", "voice"),
    )

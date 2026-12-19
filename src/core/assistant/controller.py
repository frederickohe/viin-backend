import base64

from another_fastapi_jwt_auth import AuthJWT
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.assistant.content_assistant import ContentAssistant
from core.auth.controller.authcontroller import validate_token
from core.marketing.controller.marketing_controller import current_user_id, get_db

assistant_routes = APIRouter()


class AssistantMessage(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class AssistantReply(BaseModel):
    text: str
    speech: str
    transcript: str = ""
    audio_base64: str = ""
    mime: str = "audio/mpeg"


def _reply(turn) -> AssistantReply:
    audio = base64.b64encode(turn.audio).decode("ascii") if turn.audio else ""
    return AssistantReply(
        text=turn.text,
        speech=turn.speech,
        transcript=getattr(turn, "transcript", "") or "",
        audio_base64=audio,
        mime="audio/mpeg",
    )


@assistant_routes.post("/turn", response_model=AssistantReply)
def assistant_turn(
    payload: AssistantMessage,
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    user_id = current_user_id(authjwt, db)
    return _reply(ContentAssistant(db).turn(user_id, payload.message))


@assistant_routes.post("/voice", response_model=AssistantReply)
def assistant_voice(
    file: UploadFile = File(...),
    authjwt: AuthJWT = Depends(validate_token),
    db: Session = Depends(get_db),
):
    audio = file.file.read()
    if not audio:
        raise HTTPException(status_code=400, detail="The recording was empty")
    if len(audio) > 12 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="That recording is too long")
    user_id = current_user_id(authjwt, db)
    return _reply(ContentAssistant(db).turn_from_audio(user_id, audio, file.filename or "voice.webm"))

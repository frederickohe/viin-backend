import json
import logging
import os
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from core.nlu.service.account_access import (
    find_user_by_telegram_chat_id,
    friendly_account_required_message,
    resolve_telegram_user,
    telegram_link_instruction_message,
    telegram_link_success_message,
    telegram_not_linked_message,
    telegram_unlink_success_message,
    unbind_telegram_chat,
)
from core.assistant.content_assistant import ContentAssistant
from core.webhooks.service.telegram_content import (
    HELP_MESSAGE,
    LINK_MESSAGE,
    START_MESSAGE,
    command_parts,
)
from core.webhooks.service.telegram_service import TelegramService
from utilities.dbconfig import get_db
from utilities.phone_utils import normalize_ghana_phone_number

logger = logging.getLogger(__name__)

telegram_routes = APIRouter()

_STATIC_COMMANDS = {
    "/start": START_MESSAGE,
    "/help": HELP_MESSAGE,
    "/link": LINK_MESSAGE,
}


def _telegram_user_id(chat_id: int | str) -> str:
    return f"tg:{chat_id}"


def _verify_telegram_secret(
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
) -> None:
    expected = (os.getenv("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if not expected:
        return
    if x_telegram_bot_api_secret_token != expected:
        logger.warning("Telegram webhook rejected: invalid secret token")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Telegram webhook secret",
        )


@telegram_routes.post("/telegram")
async def telegram_webhook(
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(_verify_telegram_secret),
):
    """Receives Telegram Bot API updates (set via setWebhook)."""
    payload = await request.json()
    logger.info("Received Telegram update keys: %s", sorted(payload.keys()))

    telegram_service = TelegramService()
    if not telegram_service.is_configured:
        logger.error("Telegram webhook received but TELEGRAM_BOT_TOKEN is missing")
        return {"ok": True}

    if "callback_query" in payload:
        return await _handle_callback_query(payload["callback_query"], telegram_service, db)

    message = payload.get("message") or payload.get("edited_message")
    if not message:
        return {"ok": True}

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        logger.warning("Telegram message missing chat.id")
        return {"ok": True}

    contact = message.get("contact")
    if contact and contact.get("phone_number"):
        return await _handle_phone_link(
            chat_id=chat_id,
            phone=contact.get("phone_number"),
            telegram_service=telegram_service,
            db=db,
        )

    voice = message.get("voice") or message.get("audio")
    if voice and voice.get("file_id"):
        audio = telegram_service.download_file(voice["file_id"])
        if not audio:
            telegram_service.send_message(chat_id, "I couldn't download that voice note. Try again.")
            return {"ok": True}
        user = find_user_by_telegram_chat_id(db, str(chat_id))
        if not user:
            telegram_service.send_message(chat_id, telegram_link_instruction_message())
            return {"ok": True}
        return await _handle_content(
            chat_id=chat_id,
            text="",
            telegram_service=telegram_service,
            db=db,
            user=user,
            audio=audio,
            filename="voice.ogg" if message.get("voice") else "audio.mp3",
        )

    text = (message.get("text") or "").strip()
    if not text:
        telegram_service.send_message(
            chat_id,
            "Send a text command. Try /week for this week's content ideas.",
        )
        return {"ok": True}

    command, _rest = command_parts(text)
    if command == "/unlink":
        return await _handle_unlink(chat_id=chat_id, telegram_service=telegram_service, db=db)
    if command in _STATIC_COMMANDS:
        telegram_service.send_message(chat_id, _STATIC_COMMANDS[command])
        return {"ok": True}

    user = find_user_by_telegram_chat_id(db, str(chat_id))
    if command == "/plan" and user:
        telegram_service.send_message(chat_id, "Drafting this week's ideas…")

    return await _handle_content(
        chat_id=chat_id,
        text=text,
        telegram_service=telegram_service,
        db=db,
        user=user,
    )


async def _handle_unlink(*, chat_id: int | str, telegram_service: TelegramService, db: Session) -> dict:
    user = find_user_by_telegram_chat_id(db, str(chat_id))
    if not user:
        telegram_service.send_message(chat_id, telegram_not_linked_message())
        return {"ok": True}
    unbind_telegram_chat(db, user)
    telegram_service.send_message(chat_id, telegram_unlink_success_message())
    return {"ok": True}


async def _handle_phone_link(
    *,
    chat_id: int | str,
    phone: str,
    telegram_service: TelegramService,
    db: Session,
) -> dict:
    registered = resolve_telegram_user(
        db,
        _telegram_user_id(chat_id),
        f"link {phone}",
    )
    if not registered:
        normalized = normalize_ghana_phone_number(phone)
        telegram_service.send_message(
            chat_id,
            friendly_account_required_message("telegram", phone=normalized),
        )
        return {"ok": True}
    telegram_service.send_message(chat_id, telegram_link_success_message(registered))
    return {"ok": True}


async def _handle_content(
    *,
    chat_id: int | str,
    text: str,
    telegram_service: TelegramService,
    db: Session,
    user=None,
    audio: bytes | None = None,
    filename: str = "voice.ogg",
) -> dict:
    try:
        linked = user if user is not None else find_user_by_telegram_chat_id(db, str(chat_id))
        if linked is None:
            registered = resolve_telegram_user(db, _telegram_user_id(chat_id), text)
            if registered is None:
                telegram_service.send_message(chat_id, telegram_link_instruction_message())
                return {"ok": True}
            if text.lower().startswith("link "):
                telegram_service.send_message(chat_id, telegram_link_success_message(registered))
                return {"ok": True}
            linked = registered

        assistant = ContentAssistant(db)
        if audio:
            turn = assistant.turn_from_audio(str(linked.id), audio, filename)
        else:
            turn = assistant.turn(str(linked.id), text)
        if not telegram_service.send_message(chat_id, turn.text, reply_markup=turn.markup):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to send Telegram message",
            )
        if turn.audio:
            telegram_service.send_voice(chat_id, turn.audio)
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error handling Telegram content message: %s", exc, exc_info=True)
        telegram_service.send_message(
            chat_id,
            "Something went wrong on my end. Please try again in a moment.",
        )
        return {"ok": True}


async def _handle_callback_query(callback_query: dict, telegram_service: TelegramService, db: Session) -> dict:
    message = callback_query.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    data = (callback_query.get("data") or "").strip()
    if chat_id is None:
        return {"ok": True}
    callback_id = callback_query.get("id")
    if callback_id:
        telegram_service.answer_callback_query(callback_id)
    if not data.startswith("m:"):
        telegram_service.send_message(chat_id, "That button is from the old task assistant. Send /week to continue.")
        return {"ok": True}
    return await _handle_content(
        chat_id=chat_id,
        text=data,
        telegram_service=telegram_service,
        db=db,
    )

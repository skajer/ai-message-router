"""HTTP API routera wiadomości."""

import asyncio
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic_ai.exceptions import AgentRunError, ModelConnectionError, ModelHTTPError

from app.agent import Ticket, route
from app.departments import FALLBACK
from app.mailer import MailDeliveryError
from app.schemas import ErrorOut, MessageIn, MessageOut

log = logging.getLogger("uvicorn.error")  # logger serwera, dzięki temu logi mają jeden format

# Model nie działa albo nie zdążył odpowiedzieć. To awaria (503), a nie nierozpoznana wiadomość.
MODEL_UNAVAILABLE = (ModelConnectionError, ModelHTTPError, TimeoutError)

app = FastAPI(
    title="AI Message Router",
    version="1.0.0",
    description="Agent AI czyta wiadomość i przekazuje ją mailem do właściwego działu.",
    docs_url="/api/v1/docs",
    redoc_url=None,
    openapi_url="/api/v1/openapi.json",
)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Domyślna odpowiedź 422 cytuje dane wejściowe i przy zepsutym Unicode kończy się błędem 500."""
    return JSONResponse({"detail": [{k: e[k] for k in ("loc", "msg", "type")} for e in exc.errors()]}, 422)


@app.post(
    "/api/v1/messages",
    summary="Przekaż wiadomość do właściwego działu",
    responses={
        502: {"model": ErrorOut, "description": "Serwer pocztowy nie przyjął wiadomości"},
        503: {"model": ErrorOut, "description": "Model językowy jest niedostępny"},
    },
)
async def create_message(payload: MessageIn) -> MessageOut:
    """Agent analizuje wiadomość, wybiera dział i wysyła do niego maila."""
    ticket = Ticket(sender=payload.email, message=payload.message)
    try:
        routed_by = await process(ticket)
    except MailDeliveryError as exc:
        log.error("SMTP error: %s", exc)
        raise HTTPException(502, "Nie udało się wysłać wiadomości e-mail.") from exc
    except MODEL_UNAVAILABLE as exc:
        log.error("LLM error: %r", exc)
        raise HTTPException(503, "Model językowy jest niedostępny. Spróbuj ponownie.") from exc
    log.info("Wysłano na %s (%s)", ticket.sent_to, routed_by)  # bez treści: może zawierać dane wrażliwe
    return MessageOut(
        department=ticket.sent_to,
        reply_to=ticket.sender,
        subject=ticket.subject,
        reason=ticket.reason,
        routed_by=routed_by,
    )


async def process(ticket: Ticket) -> str:
    """Zwraca `agent` albo `fallback`, zależnie od tego, kto wysłał maila."""
    try:
        await route(ticket)
    except (AgentRunError, TimeoutError) as exc:
        if ticket.sent_to:
            log.warning("Agent error after sending: %r", exc)  # mail już wyszedł, więc to nadal sukces
        elif isinstance(exc, MODEL_UNAVAILABLE):
            raise
        else:
            # Model odpowiada, ale nie użył poprawnie narzędzia. Zgłoszenie nie może zginąć.
            log.warning("Agent gave up: %r", exc)
            await asyncio.to_thread(
                ticket.send, FALLBACK, "Nowe zgłoszenie (nierozpoznane)", "Agent nie rozpoznał wiadomości."
            )
            return "fallback"
    return "agent"


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "ok"}

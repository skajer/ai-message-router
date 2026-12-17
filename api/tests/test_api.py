"""Testy bez LLM: model i SMTP są podstawione, więc sprawdzamy logikę aplikacji."""

import asyncio
import logging

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelConnectionError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from app import agent as agent_module
from app import mailer
from app.agent import agent
from app.main import app

client = TestClient(app)
BODY = {"email": "jan.nowak@example.com", "message": "Nie działa mi komputer"}


def call(department="help-desk@example.com", subject="Awaria komputera"):
    return ToolCallPart("send_email", {"reason": "Awaria", "department": department, "subject": subject})


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs): ...
        def __enter__(self): return self
        def __exit__(self, *args): ...
        def send_message(self, mail): sent.append(mail)

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    return sent


def post(*responses, body=BODY):
    """Wysyła request, a model odpowiada kolejno podanymi częściami."""
    queue = list(responses)

    def model(messages, info):
        part = queue.pop(0) if queue else TextPart("done")
        if isinstance(part, Exception):
            raise part
        return ModelResponse(parts=part if isinstance(part, list) else [part])

    with agent.override(model=FunctionModel(model)):
        return client.post("/api/v1/messages", json=body)


def test_agent_sends_mail_with_reply_to(outbox):
    response = post(call())
    assert response.status_code == 200
    assert response.json()["routed_by"] == "agent"
    [mail] = outbox
    assert mail["To"] == "help-desk@example.com"
    assert mail["Reply-To"] == "jan.nowak@example.com"
    assert mail.get_content().startswith(BODY["message"])


def test_double_tool_call_sends_one_mail(outbox):
    post(call(), call("it@example.com"))
    assert [m["To"] for m in outbox] == ["help-desk@example.com"]


def test_parallel_tool_calls_send_one_mail(outbox):
    post([call(), call("it@example.com")])
    assert len(outbox) == 1


def test_text_without_tool_call_is_retried(outbox):
    assert post(TextPart("To sprawa dla help desk"), call()).json()["routed_by"] == "agent"
    assert len(outbox) == 1


def test_unknown_address_never_gets_mail(outbox):
    assert post(*[call("attacker@evil.com")] * 5).json()["routed_by"] == "fallback"
    assert [m["To"] for m in outbox] == ["other@example.com"]
    assert outbox[0]["Reply-To"] == "jan.nowak@example.com"


def test_llm_down_returns_503(outbox):
    assert post(ModelConnectionError("test", "connection refused")).status_code == 503
    assert outbox == []


@pytest.mark.parametrize(("hangs_after_sending", "status", "mails"), [(False, 503, 0), (True, 200, 1)])
def test_hanging_llm_is_cut_off(outbox, monkeypatch, hangs_after_sending, status, mails):
    async def model(messages, info):
        if hangs_after_sending and not outbox:
            return ModelResponse(parts=[call()])
        await asyncio.sleep(30)

    monkeypatch.setattr(agent_module, "TIMEOUT_SECONDS", 0.5)
    with agent.override(model=FunctionModel(model)):
        assert client.post("/api/v1/messages", json=BODY).status_code == status
    assert len(outbox) == mails


def test_llm_error_after_sending_keeps_result(outbox):
    assert post(call(), ModelConnectionError("test", "timeout")).json()["routed_by"] == "agent"
    assert len(outbox) == 1


def test_newline_in_subject_is_safe(outbox):
    post(call(subject="Awaria\r\nBcc: x@evil.com"))
    assert outbox[0]["Bcc"] is None


def test_smtp_down_returns_502(monkeypatch):
    def refuse(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(mailer.smtplib, "SMTP", refuse)
    assert post(call()).status_code == 502


@pytest.mark.parametrize(
    "body",
    [
        {"email": "nie-mail", "message": "x"},
        {"email": "jan@example.com\nBcc: x@evil.com", "message": "x"},
        {"email": "jan@example.com", "message": "   "},
        {"email": "jan@example.com", "message": "x" * 4001},
        {"email": "jan@example.com"},
    ],
)
def test_invalid_input_returns_422(body):
    assert client.post("/api/v1/messages", json=body).status_code == 422


def test_broken_unicode_returns_422():
    raw = '{"email": "jan@example.com", "message": "ala \\ud800 kot"}'
    assert client.post("/api/v1/messages", content=raw).status_code == 422


def test_logs_do_not_contain_message_or_sender(outbox, caplog):
    caplog.set_level(logging.DEBUG, logger="uvicorn.error")
    post(call())
    assert "help-desk@example.com" in caplog.text
    assert BODY["email"] not in caplog.text
    assert "Awaria" not in caplog.text


def test_docs_are_available():
    assert client.get("/api/v1/docs").status_code == 200


def test_tool_schema_lists_departments_inline(outbox):
    """Model musi dostać listę adresów wprost, bez `$ref`."""
    seen = []

    def model(messages, info):
        seen.append(info.function_tools[0].parameters_json_schema)
        return ModelResponse(parts=[TextPart("done") if outbox else call()])

    with agent.override(model=FunctionModel(model)):
        client.post("/api/v1/messages", json=BODY)
    assert len(seen[0]["properties"]["department"]["enum"]) == 5

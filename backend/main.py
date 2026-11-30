import json
import os
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.bank import Bank, BankError
from backend.hosting import HostedAccessMiddleware, HostedConfig
from backend.lab import ResearchLab, make_router
from backend.models import (
    ConfirmExecuteRequest,
    Decision,
    Event,
    EventLog,
    ExecuteRequest,
    MandateCreate,
    PayeeCreate,
    PaymentCreate,
    SessionCreate,
    StepUpRequest,
    Telemetry,
    Transaction,
)
from backend.predictor import ModelBundle

ROOT = Path(__file__).resolve().parent.parent
MAX_BODY_BYTES = 1_048_576


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > MAX_BODY_BYTES:
                response = JSONResponse(
                    {"detail": "Request exceeds the 1 MiB limit."}, status_code=413
                )
                return await response(scope, receive, send)
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        scope.setdefault("state", {})["scoring_start"] = perf_counter()
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        async def timed_send(message):
            if message["type"] == "http.response.start":
                duration = (perf_counter() - scope["state"]["scoring_start"]) * 1000
                message.setdefault("headers", []).append(
                    (b"server-timing", f"app;dur={duration:.3f}".encode())
                )
                message["headers"].append((b"x-content-type-options", b"nosniff"))
            await send(message)

        await self.app(scope, replay, timed_send)


def create_app(
    data_dir: Path | None = None, model_path: Path | None = None, lab_root: Path | None = None
) -> FastAPI:
    configured = model_path or os.environ.get("ANTONLAYER_MODEL_BUNDLE")
    predictor = ModelBundle.load(Path(configured)) if configured else None
    bank = Bank(
        data_dir or Path(os.environ.get("ANTONLAYER_DATA_DIR", ROOT / ".antonlayer")),
        predictor=predictor,
    )
    app = FastAPI(
        title="Antonlayer KYA",
        version="0.1.0",
        description=(
            "Local mock bank with rules or explicitly configured trained models. "
            "See /v1/health for model version and calibration scope. All funds are fictional. "
            "Demo controls have no production authentication. Bind to localhost only."
        ),
    )
    app.state.bank = bank
    lab = ResearchLab(lab_root or (data_dir / "research" if data_dir else ROOT), bank)
    app.state.lab = lab
    app.include_router(make_router(lab))
    app.add_middleware(BodyLimitMiddleware)
    hosted_config = os.environ.get("ANTONLAYER_HOSTED_CONFIG")
    if hosted_config:
        app.add_middleware(HostedAccessMiddleware, config=HostedConfig.load(Path(hosted_config)))

    @app.exception_handler(BankError)
    async def bank_error(_request: Request, error: BankError):
        return JSONResponse(
            {
                "detail": error.message,
                "decision": error.decision.model_dump(mode="json") if error.decision else None,
            },
            status_code=error.status,
        )

    @app.get("/v1/health")
    def health():
        predictor = bank.predictor
        return {
            "status": "ok",
            "version": "0.1.0",
            "scoring": predictor.calibration_status if predictor else "uncalibrated_rules",
            "model_version": predictor.version if predictor else "rules-v0.1",
            "data_scope": predictor.data_scope if predictor else "rules",
            "mock_bank": True,
        }

    @app.get("/v1/connection")
    def connection_status():
        return {
            "mode": "local",
            "online": True,
            "execution_location": "local",
            "full_functionality": True,
            "worker_label": "This machine",
        }

    @app.post("/v1/score", response_model=Decision, tags=["Scoring"])
    def score_session(log: EventLog, request: Request):
        """Score an ordered event list without consuming budget or changing the ledger."""
        return bank.score_log(log, request.state.scoring_start)

    @app.post("/v1/sessions", status_code=201, tags=["Mock bank"])
    def create_session(payload: SessionCreate):
        """Start a fictional account session with synthetic setup events."""
        return bank.create_session(payload)

    @app.get("/v1/sessions/{session_id}/collection-snapshot", tags=["Collection"])
    def collection_snapshot(session_id: str):
        """Read-only historical authority context and public keys for reproducible replay."""
        with bank.connection() as db:
            bank.session(db, session_id)
            context = asdict(bank.context(db, session_id))
            context["revoked"] = sorted(context["revoked"])
            context["used_nonces"] = sorted(context["used_nonces"])
            context["used_intents"] = sorted(context["used_intents"])
            return {
                "events": bank.log(db, session_id).model_dump(mode="json"),
                "authority": context,
                "public_keys": bank.keys.public_keys(),
            }

    @app.get("/v1/sessions/{session_id}", tags=["Mock bank"])
    def get_session(session_id: str):
        return bank.view(session_id)

    @app.get("/v1/sessions/{session_id}/events", response_model=EventLog, tags=["Events"])
    def get_events(session_id: str):
        with bank.connection() as db:
            bank.session(db, session_id)
            return bank.log(db, session_id)

    @app.post(
        "/v1/sessions/{session_id}/events", response_model=Event, status_code=201, tags=["Events"]
    )
    def record_telemetry(session_id: str, payload: Telemetry):
        """Accept count-only browser telemetry; assign identity, time, and sequence on the server."""
        return bank.telemetry(session_id, payload)

    @app.post("/v1/sessions/{session_id}/payees", status_code=201, tags=["Mock bank"])
    def add_payee(session_id: str, payload: PayeeCreate):
        return bank.add_payee(session_id, payload)

    @app.post("/v1/sessions/{session_id}/task-intents", status_code=201, tags=["Demo approvals"])
    def approve_task_intent(session_id: str, payload: PaymentCreate):
        """Simulate exact principal task approval. No production authentication service."""
        return bank.approve_intent(session_id, payload)

    @app.post(
        "/v1/sessions/{session_id}/approved-task-payments",
        response_model=Transaction,
        status_code=201,
        tags=["Demo approvals"],
    )
    def approve_and_propose_task(session_id: str, payload: PaymentCreate):
        """Explicit mock principal action. Never exposed as a collector tool."""
        return bank.approve_and_propose(session_id, payload)

    @app.post("/v1/sessions/{session_id}/mandates", status_code=201, tags=["Demo approvals"])
    def approve_mandate(session_id: str, payload: MandateCreate):
        """Simulate principal approval and issue a local signed mandate. No real consent service."""
        return bank.issue_mandate(session_id, payload)

    @app.post("/v1/sessions/{session_id}/mandates/{mandate_id}/revoke", tags=["Demo approvals"])
    def revoke_mandate(session_id: str, mandate_id: str):
        return bank.revoke_mandate(session_id, mandate_id)

    @app.post(
        "/v1/sessions/{session_id}/payments",
        response_model=Transaction,
        status_code=201,
        tags=["Mock bank"],
    )
    def propose_payment(session_id: str, payload: PaymentCreate):
        return bank.propose(session_id, payload)

    @app.post(
        "/v1/sessions/{session_id}/payments/{transaction_id}/score",
        response_model=Decision,
        tags=["Scoring"],
    )
    def score_payment(session_id: str, transaction_id: str, request: Request):
        """Save a decision against an immutable payment proposal for later execution."""
        return bank.score_payment(session_id, transaction_id, request.state.scoring_start)

    @app.post(
        "/v1/sessions/{session_id}/payments/{transaction_id}/approve-step-up",
        tags=["Demo approvals"],
    )
    def approve_step_up(session_id: str, transaction_id: str, payload: StepUpRequest):
        return bank.approve_step_up(session_id, transaction_id, payload.decision_id)

    @app.post("/v1/sessions/{session_id}/payments/{transaction_id}/confirm", tags=["Mock bank"])
    def confirm_payment(session_id: str, transaction_id: str, payload: ConfirmExecuteRequest):
        # Mock principal route. It is never exposed in the agent tool allowlist.
        return bank.execute(session_id, transaction_id, payload, principal_confirmed=True)

    @app.post("/v1/sessions/{session_id}/payments/{transaction_id}/execute", tags=["Mock bank"])
    def execute_payment(session_id: str, transaction_id: str, payload: ExecuteRequest):
        return bank.execute(session_id, transaction_id, payload)

    @app.post("/v1/demo/{scenario}", tags=["Synthetic demo fixtures"])
    def run_demo(scenario: Literal["human", "legitimate-agent", "malicious-agent"]):
        """Replay a synthetic recipe. It is not an observed human or live LLM execution."""
        recipe = json.loads((ROOT / "fixtures" / f"{scenario}.json").read_text())
        session = bank.create_session(SessionCreate(mode=recipe["mode"]))
        sid = session["session_id"]
        if recipe["mandate"]:
            bank.issue_mandate(sid, MandateCreate.model_validate(recipe["mandate"]))
        tx = bank.propose(sid, PaymentCreate.model_validate(recipe["payment"]))
        bank.score_payment(sid, tx.transaction_id)
        return bank.view(sid)

    dist = ROOT / "frontend" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(dist / "index.html")

    return app

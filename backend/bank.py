import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from backend.models import (
    Client,
    Decision,
    Device,
    Event,
    EventLog,
    ExecuteRequest,
    MandateCreate,
    PayeeCreate,
    PaymentCreate,
    Reason,
    SessionCreate,
    Telemetry,
    Transaction,
)
from backend.predictor import ModelBundle
from backend.scoring import score
from backend.security import (
    AGENT_ID,
    AUDIENCE,
    ISSUER,
    IntentClaims,
    Keyring,
    MandateClaims,
    SecurityContext,
    digest_payment,
)


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def identifier(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class BankError(Exception):
    def __init__(self, message: str, status: int = 409, decision: Decision | None = None):
        self.message, self.status, self.decision = message, status, decision


class Bank:
    def __init__(self, directory: Path, predictor: ModelBundle | None = None):
        directory.mkdir(parents=True, exist_ok=True)
        self.database = directory / "bank.sqlite3"
        self.keys = Keyring(directory / "keys")
        self.predictor = predictor
        with self.connection(write=True) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, principal_id TEXT NOT NULL, mode TEXT NOT NULL,
                    balance_minor INTEGER NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                    created_at_ms INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS payees (
                    id TEXT NOT NULL, session_id TEXT NOT NULL, name TEXT NOT NULL,
                    category TEXT NOT NULL, known INTEGER NOT NULL,
                    PRIMARY KEY (session_id, id)
                );
                CREATE TABLE IF NOT EXISTS events (
                    session_id TEXT NOT NULL, sequence INTEGER NOT NULL,
                    timestamp_ms INTEGER NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY (session_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS mandates (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
                    token TEXT NOT NULL, claims TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS intents (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, token TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS payments (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, payload TEXT NOT NULL,
                    decision TEXT, approved_digest TEXT, receipt TEXT,
                    mandate_id TEXT, amount_minor INTEGER NOT NULL, executed_at_ms INTEGER,
                    idempotency_key TEXT UNIQUE NOT NULL, nonce TEXT UNIQUE NOT NULL
                );
            """)
            if "setup" not in {row["name"] for row in db.execute("PRAGMA table_info(sessions)")}:
                db.execute("ALTER TABLE sessions ADD COLUMN setup TEXT NOT NULL DEFAULT 'demo'")

            if "active_intent_id" not in {
                row["name"] for row in db.execute("PRAGMA table_info(sessions)")
            }:
                db.execute("ALTER TABLE sessions ADD COLUMN active_intent_id TEXT")

    @contextmanager
    def connection(self, *, write=False):
        db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def session(db, session_id):
        row = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if row is None:
            raise BankError("Session not found.", 404)
        return row

    @staticmethod
    def payment(db, session_id, transaction_id):
        row = db.execute(
            "SELECT * FROM payments WHERE id=? AND session_id=?", (transaction_id, session_id)
        ).fetchone()
        if row is None:
            raise BankError("Payment not found.", 404)
        return row

    def append(self, db, session, event_type, *, timestamp=None, source="server", **kwargs):
        latest = db.execute(
            "SELECT sequence, timestamp_ms FROM events WHERE session_id=? ORDER BY sequence DESC LIMIT 1",
            (session["id"],),
        ).fetchone()
        sequence = latest["sequence"] + 1 if latest else 1
        if sequence > 2000:
            raise BankError("Session event limit reached. Start a new demo session.")
        timestamp = max(timestamp or now_ms(), latest["timestamp_ms"] if latest else 0)
        channel = {"human": "browser", "agent": "tool", "script": "http"}[session["mode"]]
        event = Event(
            event_id=identifier("evt"),
            session_id=session["id"],
            principal_id=session["principal_id"],
            timestamp_ms=timestamp,
            server_sequence=sequence,
            event_type=event_type,
            source=source,
            client=Client(control_channel=channel),
            device=Device(),
            **kwargs,
        )
        db.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?)",
            (
                session["id"],
                sequence,
                timestamp,
                event.model_dump_json(),
            ),
        )
        return event

    def create_session(self, request: SessionCreate):
        sid = identifier("ses")
        with self.connection(write=True) as db:
            db.execute(
                "INSERT INTO sessions (id,principal_id,mode,balance_minor,version,created_at_ms,setup) VALUES (?, ?, ?, ?, 1, ?, ?)",
                (
                    sid,
                    identifier("principal"),
                    request.mode,
                    12_500_000,
                    now_ms(),
                    request.setup,
                ),
            )
            for pid, name, category, known in [
                ("aster-utilities", "Aster Utilities", "utilities", 1),
                ("meera-rao", "Meera Rao", "personal", 1),
                ("orbit-services", "Orbit Services", "services", 0),
            ]:
                db.execute(
                    "INSERT INTO payees VALUES (?, ?, ?, ?, ?)",
                    (
                        pid,
                        sid,
                        name,
                        category,
                        known,
                    ),
                )
            session = self.session(db, sid)
            if request.setup == "observed":
                self.append(db, session, "api_call", page="session_start")
            else:
                # Synthetic demo setup must never enter an observed collection.
                offsets = [0, 1200, 3500, 5100] if request.mode == "human" else [0, 80, 160, 240]
                start = now_ms() - offsets[-1]
                for event_type, page, offset in zip(
                    ["page_view", "form_submit", "api_call", "page_view"],
                    ["login", "login", "balance", "overview"],
                    offsets,
                    strict=True,
                ):
                    self.append(db, session, event_type, page=page, timestamp=start + offset)
        return self.view(sid)

    def log(self, db, session_id, transaction_id=None) -> EventLog:
        events = [
            Event.model_validate_json(row["payload"])
            for row in db.execute(
                "SELECT payload FROM events WHERE session_id=? ORDER BY sequence", (session_id,)
            )
        ]
        if transaction_id:
            for index, event in enumerate(events):
                if event.transaction and event.transaction.transaction_id == transaction_id:
                    return EventLog(events[: index + 1])
            raise BankError("Payment event not found.", 404)
        return EventLog(events)

    def view(self, session_id):
        with self.connection() as db:
            session = dict(self.session(db, session_id))
            session["session_id"] = session.pop("id")
            payees = [
                dict(row)
                for row in db.execute(
                    "SELECT id, name, category AS merchant_category, known FROM payees WHERE session_id=?",
                    (session_id,),
                )
            ]
            mandates = [
                dict(row)
                for row in db.execute(
                    "SELECT id, claims, revoked FROM mandates WHERE session_id=? ORDER BY rowid DESC",
                    (session_id,),
                )
            ]
            for mandate in mandates:
                mandate["claims"] = json.loads(mandate["claims"])
            payments = [
                {
                    "transaction": json.loads(row["payload"]),
                    "decision": json.loads(row["decision"]) if row["decision"] else None,
                    "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
                }
                for row in db.execute(
                    "SELECT * FROM payments WHERE session_id=? ORDER BY rowid DESC", (session_id,)
                )
            ]
            return {
                **session,
                "payees": payees,
                "mandates": mandates,
                "payments": payments,
                "events": self.log(db, session_id).model_dump(mode="json"),
                "data_provenance": "observed_local_interactions"
                if session["setup"] == "observed"
                else "synthetic_demo_setup_and_local_interactions",
            }

    def telemetry(self, session_id, request: Telemetry):
        with self.connection(write=True) as db:
            session = self.session(db, session_id)
            event = self.append(
                db,
                session,
                request.event_type,
                source="client",
                page=request.page,
                interaction_count=request.interaction_count,
                invoice_reference=request.invoice_reference,
            )
        return event

    def add_payee(self, session_id, request: PayeeCreate):
        pid = identifier("payee")
        with self.connection(write=True) as db:
            session = self.session(db, session_id)
            db.execute(
                "INSERT INTO payees VALUES (?, ?, ?, ?, 0)",
                (
                    pid,
                    session_id,
                    request.name.strip(),
                    request.merchant_category,
                ),
            )
            self.append(db, session, "api_call", page="add_payee")
        return {"payee_id": pid}

    def issue_mandate(self, session_id, request: MandateCreate):
        with self.connection(write=True) as db:
            session = self.session(db, session_id)
            if session["mode"] == "human":
                raise BankError("A direct human session does not need an agent mandate.")
            for pid in request.payee_ids:
                if not db.execute(
                    "SELECT 1 FROM payees WHERE session_id=? AND id=?", (session_id, pid)
                ).fetchone():
                    raise BankError("A mandate payee does not exist in this session.", 422)
            now = now_ms() // 1000
            claims = MandateClaims(
                iss=ISSUER,
                aud=AUDIENCE,
                sub=session["principal_id"],
                agent_id=AGENT_ID,
                jti=identifier("mandate"),
                iat=now,
                nbf=now,
                exp=now + request.valid_for_seconds,
                version=1,
                payee_ids=request.payee_ids,
                max_amount_minor=request.max_amount_minor,
                budget_minor=request.budget_minor,
                max_transactions=request.max_transactions,
                window_seconds=600,
                currency="INR",
            )
            token = self.keys.issue_mandate(claims)
            db.execute(
                "INSERT INTO mandates VALUES (?, ?, ?, ?, 0)",
                (
                    claims.jti,
                    session_id,
                    token,
                    claims.model_dump_json(),
                ),
            )
            db.execute("UPDATE sessions SET version=version+1 WHERE id=?", (session_id,))
            self.append(db, session, "form_submit", page="mandate_approval")
        return {"mandate_id": claims.jti, "claims": claims.model_dump()}

    def revoke_mandate(self, session_id, mandate_id):
        with self.connection(write=True) as db:
            session = self.session(db, session_id)
            updated = db.execute(
                "UPDATE mandates SET revoked=1 WHERE id=? AND session_id=?",
                (mandate_id, session_id),
            )
            if not updated.rowcount:
                raise BankError("Mandate not found.", 404)
            db.execute("UPDATE sessions SET version=version+1 WHERE id=?", (session_id,))
            self.append(db, session, "api_call", page="mandate_revoked")
        return {"revoked": True}

    def approve_intent(self, session_id, request: PaymentCreate):
        """Mock principal route, excluded from the agent tool allowlist."""
        with self.connection(write=True) as db:
            return self._approve_intent(db, session_id, request)

    def _approve_intent(self, db, session_id, request):
        session = self.session(db, session_id)
        if session["mode"] == "human":
            raise BankError("Direct human sessions use transaction step-up approval.", 422)
        if not db.execute(
            "SELECT 1 FROM payees WHERE session_id=? AND id=?", (session_id, request.payee_id)
        ).fetchone():
            raise BankError("Payee not found.", 404)
        now = now_ms() // 1000
        claims = IntentClaims(
            iss=ISSUER,
            aud=AUDIENCE,
            sub=session["principal_id"],
            jti=identifier("intent"),
            iat=now,
            nbf=now,
            exp=now + 3600,
            session_id=session_id,
            agent_id=AGENT_ID,
            payee_id=request.payee_id,
            amount_minor=request.amount_minor,
            currency="INR",
        )
        token = self.keys.issue_intent(claims)
        db.execute("INSERT INTO intents VALUES (?, ?, ?)", (claims.jti, session_id, token))
        db.execute(
            "UPDATE sessions SET active_intent_id=?, version=version+1 WHERE id=?",
            (claims.jti, session_id),
        )
        return {"intent_id": claims.jti, "claims": claims.model_dump()}

    def approve_and_propose(self, session_id, request: PaymentCreate):
        """Explicit principal approval and its exact proposal share one transaction."""
        with self.connection(write=True) as db:
            self._approve_intent(db, session_id, request)
            return self._propose(db, session_id, request)

    def propose(self, session_id, request: PaymentCreate):
        with self.connection(write=True) as db:
            return self._propose(db, session_id, request)

    def _propose(self, db, session_id, request):
        session = self.session(db, session_id)
        payee = db.execute(
            "SELECT * FROM payees WHERE session_id=? AND id=?", (session_id, request.payee_id)
        ).fetchone()
        if payee is None:
            raise BankError("Payee not found.", 404)
        delegated = session["mode"] != "human"
        mandate = db.execute(
            "SELECT * FROM mandates WHERE session_id=? ORDER BY rowid DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        intent = db.execute(
            "SELECT token FROM intents WHERE id=? AND session_id=?",
            (session["active_intent_id"], session_id),
        ).fetchone()
        tx = Transaction(
            transaction_id=identifier("txn"),
            amount_minor=request.amount_minor,
            payee_id=payee["id"],
            new_payee=not bool(payee["known"]),
            merchant_category=payee["category"],
            delegated=delegated,
            agent_id=AGENT_ID if delegated else None,
            mandate_token=mandate["token"] if delegated and mandate else None,
            intent_token=intent["token"] if intent else None,
            nonce=identifier("nonce"),
            idempotency_key=identifier("idem"),
        )
        if delegated:
            tx.request_token = self.keys.sign_request(
                tx, session_id, session["principal_id"], now_ms()
            )
        self.append(db, session, "transaction", page="payments", transaction=tx)
        db.execute(
            "INSERT INTO payments (id, session_id, payload, amount_minor, idempotency_key, nonce) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                tx.transaction_id,
                session_id,
                tx.model_dump_json(),
                tx.amount_minor,
                tx.idempotency_key,
                tx.nonce,
            ),
        )
        return tx

    def context(self, db, session_id, at_ms=None) -> SecurityContext:
        at_ms = at_ms if at_ms is not None else now_ms()
        row = db.execute(
            "SELECT version, mode, setup, active_intent_id FROM sessions WHERE id=?", (session_id,)
        ).fetchone()
        context = SecurityContext(
            now_ms=at_ms,
            state_version=row["version"] if row else 0,
            delegation_required=row["mode"] != "human" if row else None,
            intent_required=bool(row and row["mode"] != "human" and row["setup"] == "observed"),
            active_intent_id=row["active_intent_id"] if row else None,
        )
        for payment in db.execute(
            "SELECT payload FROM payments WHERE session_id=? AND receipt IS NOT NULL", (session_id,)
        ):
            token = json.loads(payment["payload"]).get("intent_token")
            if token:
                import jwt

                context.used_intents.add(
                    jwt.decode(token, options={"verify_signature": False})["jti"]
                )
        for grant in db.execute(
            "SELECT id, claims, revoked FROM mandates WHERE session_id=?", (session_id,)
        ):
            mid = grant["id"]
            if grant["revoked"]:
                context.revoked.add(mid)
            context.spent[mid] = db.execute(
                "SELECT COALESCE(SUM(amount_minor), 0) FROM payments WHERE mandate_id=? AND receipt IS NOT NULL",
                (mid,),
            ).fetchone()[0]
            window = json.loads(grant["claims"])["window_seconds"] * 1000
            context.counts[mid] = db.execute(
                "SELECT COUNT(*) FROM payments WHERE mandate_id=? AND executed_at_ms>=? AND receipt IS NOT NULL",
                (mid, at_ms - window),
            ).fetchone()[0]
        context.used_nonces = {
            r["nonce"]
            for r in db.execute(
                "SELECT nonce FROM payments WHERE session_id=? AND receipt IS NOT NULL",
                (session_id,),
            )
        }
        return context

    def score_log(self, log: EventLog, started=None):
        with self.connection() as db:
            context = self.context(db, log.root[0].session_id)
            return score(log, self.keys, context, started, predictor=self.predictor)

    def score_payment(self, session_id, transaction_id, started=None):
        with self.connection(write=True) as db:
            self.session(db, session_id)
            payment = self.payment(db, session_id, transaction_id)
            if payment["receipt"]:
                raise BankError("This payment is already complete.")
            log = self.log(db, session_id, transaction_id)
            decision = score(
                log, self.keys, self.context(db, session_id), started, predictor=self.predictor
            )
            old = Decision.from_saved_json(payment["decision"]) if payment["decision"] else None
            tx = Transaction.model_validate_json(payment["payload"])
            retain_approval = bool(
                old
                and payment["approved_digest"]
                == old.transaction_digest
                == decision.transaction_digest
                == digest_payment(tx, session_id, log.root[0].principal_id)
                and old.expires_at_ms > now_ms()
                and old.state_version == decision.state_version
                and old.model_version == decision.model_version
                and old.policy_version == decision.policy_version
                and old.scoring_contract_version == decision.scoring_contract_version
                and old.action == decision.action == "step_up"
                and decision.mandate_status in {"valid", "not_applicable"}
            )
            if retain_approval:
                # Repeated scoring must neither discard consent nor extend its lifetime.
                decision.expires_at_ms = min(decision.expires_at_ms, old.expires_at_ms)
                decision.reasons.append(
                    Reason(
                        code="PAYMENT_APPROVAL_RETAINED",
                        message="The existing approval still covers this exact payment and authority state.",
                    )
                )
            db.execute(
                "UPDATE payments SET decision=?, approved_digest=? WHERE id=?",
                (
                    decision.model_dump_json(),
                    payment["approved_digest"] if retain_approval else None,
                    transaction_id,
                ),
            )
        return decision

    def approve_step_up(self, session_id, transaction_id, decision_id):
        with self.connection(write=True) as db:
            session = self.session(db, session_id)
            payment = self.payment(db, session_id, transaction_id)
            if not payment["decision"] or payment["receipt"]:
                raise BankError("Score a pending payment before approval.")
            decision = Decision.from_saved_json(payment["decision"])
            if decision.decision_id != decision_id or decision.action != "step_up":
                raise BankError("This decision does not permit step-up approval.")
            if decision.expires_at_ms <= now_ms() or decision.state_version != session["version"]:
                raise BankError("The decision is stale. Score the payment again.")
            tx = Transaction.model_validate_json(payment["payload"])
            if tx.delegated:
                # Approval cannot invent missing delegation or override scope failures.
                verification = self.keys.verify(
                    tx,
                    session_id,
                    session["principal_id"],
                    self.context(db, session_id),
                    automation_suspected=True,
                )
                if verification.override:
                    raise BankError(
                        "Issue valid delegated authority and propose a new payment first."
                    )
            db.execute(
                "UPDATE payments SET approved_digest=? WHERE id=?",
                (
                    decision.transaction_digest,
                    transaction_id,
                ),
            )
            self.append(db, session, "form_submit", page="payment_step_up_approval")
        return {"approved": True, "transaction_digest": decision.transaction_digest}

    def execute(
        self, session_id, transaction_id, request: ExecuteRequest, *, principal_confirmed=False
    ):
        with self.connection(write=True) as db:
            session = self.session(db, session_id)
            payment = self.payment(db, session_id, transaction_id)
            tx = Transaction.model_validate_json(payment["payload"])
            if request.idempotency_key != tx.idempotency_key:
                raise BankError("The idempotency key does not match this payment.")
            if payment["receipt"]:
                return json.loads(payment["receipt"])
            if not payment["decision"]:
                raise BankError("Score the payment before execution.")
            saved = Decision.from_saved_json(payment["decision"])
            if request.decision_id != saved.decision_id:
                raise BankError("The decision does not belong to this payment.")
            if saved.expires_at_ms <= now_ms() or saved.state_version != session["version"]:
                raise BankError("The decision is stale. Score the payment again.")
            if saved.transaction_digest != digest_payment(tx, session_id, session["principal_id"]):
                raise BankError("Payment data changed after scoring.")
            current = score(
                self.log(db, session_id, transaction_id),
                self.keys,
                self.context(db, session_id),
                predictor=self.predictor,
            )
            if (
                current.model_version != saved.model_version
                or current.policy_version != saved.policy_version
                or current.scoring_contract_version != saved.scoring_contract_version
            ):
                raise BankError("Scoring model or policy changed. Score the payment again.")
            approved = (
                current.action == "step_up"
                and current.mandate_status in {"valid", "not_applicable"}
                and (
                    payment["approved_digest"] == current.transaction_digest or principal_confirmed
                )
            )
            if current.action != "allow" and not approved:
                raise BankError("The KYA decision prevents payment execution.", decision=current)
            if session["balance_minor"] < tx.amount_minor:
                raise BankError("The fictional account has insufficient funds.")
            verification = self.keys.verify(
                tx,
                session_id,
                session["principal_id"],
                self.context(db, session_id),
                automation_suspected=session["mode"] != "human",
            )
            if verification.override:
                raise BankError("Current delegated authority prevents execution.", decision=current)
            if principal_confirmed and current.action == "step_up":
                db.execute(
                    "UPDATE payments SET approved_digest=? WHERE id=?",
                    (current.transaction_digest, transaction_id),
                )
                self.append(db, session, "form_submit", page="payment_step_up_approval")
            executed = now_ms()
            receipt = {
                "receipt_id": identifier("receipt"),
                "transaction_id": transaction_id,
                "status": "completed",
                "amount_minor": tx.amount_minor,
                "currency": "INR",
                "payee_id": tx.payee_id,
                "balance_minor": session["balance_minor"] - tx.amount_minor,
                "executed_at_ms": executed,
                "fictional_funds": True,
            }
            db.execute(
                "UPDATE payments SET receipt=?, mandate_id=?, executed_at_ms=? WHERE id=?",
                (json.dumps(receipt), verification.mandate_id, executed, transaction_id),
            )
            db.execute(
                "UPDATE sessions SET balance_minor=balance_minor-?, version=version+1 WHERE id=?",
                (
                    tx.amount_minor,
                    session_id,
                ),
            )
            db.execute(
                "UPDATE payees SET known=1 WHERE session_id=? AND id=?", (session_id, tx.payee_id)
            )
            self.append(db, session, "api_call", page="payment_completed")
        return receipt

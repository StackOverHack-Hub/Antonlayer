import hashlib
import hmac
import json
from dataclasses import dataclass, field
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pydantic import Field, ValidationError

from backend.models import Action, Identifier, Model, Money, Reason, Transaction

ISSUER = "antonlayer-local-bank"
AUDIENCE = "antonlayer-local-bank"
AGENT_ID = "demo-agent"


def digest_payment(tx: Transaction, session_id: str, principal_id: str) -> str:
    payload = {
        "session_id": session_id,
        "principal_id": principal_id,
        "transaction": tx.model_dump(
            exclude={"request_token", "mandate_token"}
            | ({"intent_token"} if tx.intent_token is None else set())
        ),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


class MandateClaims(Model):
    iss: str
    aud: str
    sub: Identifier
    agent_id: Identifier
    jti: Identifier
    iat: int
    nbf: int
    exp: int
    version: int = Field(ge=1, le=1)
    payee_ids: list[Identifier] = Field(min_length=1)
    max_amount_minor: Money
    budget_minor: Money
    max_transactions: int = Field(ge=1)
    window_seconds: int = Field(ge=1)
    currency: str


class IntentClaims(Model):
    iss: str
    aud: str
    sub: Identifier
    jti: Identifier
    iat: int
    nbf: int
    exp: int
    session_id: Identifier
    agent_id: Identifier
    payee_id: Identifier
    amount_minor: Money
    currency: str


class RequestClaims(Model):
    iss: str
    aud: str
    sub: Identifier
    jti: Identifier
    iat: int
    nbf: int
    exp: int
    method: str
    path: str
    transaction_digest: str
    mandate_digest: str


@dataclass
class SecurityContext:
    now_ms: int
    state_version: int = 0
    revoked: set[str] = field(default_factory=set)
    spent: dict[str, int] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    used_nonces: set[str] = field(default_factory=set)
    delegation_required: bool | None = None
    intent_required: bool = False
    active_intent_id: str | None = None
    used_intents: set[str] = field(default_factory=set)


@dataclass
class Verification:
    identity_status: str = "not_applicable"
    mandate_status: str = "not_applicable"
    override: Action | None = None
    hard_failure: bool = False
    reasons: list[Reason] = field(default_factory=list)
    mandate_id: str | None = None


class Keyring:
    """Local demo issuer and agent. Never use this mock enrollment flow in a bank."""

    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        self.issuer_key = self._load_or_create(directory / "issuer.pem")
        self.agent_key = self._load_or_create(directory / "agent.pem")
        self.issuer_public_key = self.issuer_key.public_key()
        self.agent_public_key = self.agent_key.public_key()

    @classmethod
    def synthetic(cls, seed: int):
        """Deterministic PUBLIC simulation keys; never trusted by the live mock bank."""
        result = cls.__new__(cls)
        result.issuer_key = Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(f"antonlayer-synthetic-issuer-{seed}".encode()).digest()
        )
        result.agent_key = Ed25519PrivateKey.from_private_bytes(
            hashlib.sha256(f"antonlayer-synthetic-agent-{seed}".encode()).digest()
        )
        result.issuer_public_key = result.issuer_key.public_key()
        result.agent_public_key = result.agent_key.public_key()
        return result

    def public_keys(self) -> dict[str, str]:
        return {
            name: key.public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            ).decode()
            for name, key in [("issuer", self.issuer_public_key), ("agent", self.agent_public_key)]
        }

    @classmethod
    def from_public_keys(cls, keys: dict[str, str]):
        result = cls.__new__(cls)
        for name in ("issuer", "agent"):
            key = serialization.load_pem_public_key(keys[name].encode())
            if not isinstance(key, Ed25519PublicKey):
                raise ValueError("Expected Ed25519 public key")
            setattr(result, f"{name}_public_key", key)
        return result

    @staticmethod
    def _load_or_create(path: Path) -> Ed25519PrivateKey:
        if path.exists():
            key = serialization.load_pem_private_key(path.read_bytes(), password=None)
            if not isinstance(key, Ed25519PrivateKey):
                raise ValueError("Expected an Ed25519 demo key")
            return key
        key = Ed25519PrivateKey.generate()
        data = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        try:
            with path.open("xb") as stream:
                path.chmod(0o600)
                stream.write(data)
        except FileExistsError:
            return Keyring._load_or_create(path)
        return key

    def issue_mandate(self, claims: MandateClaims) -> str:
        return jwt.encode(
            claims.model_dump(),
            self.issuer_key,
            algorithm="EdDSA",
            headers={"kid": "local-issuer", "typ": "antonlayer-mandate+jwt"},
        )

    def issue_intent(self, claims: IntentClaims) -> str:
        return jwt.encode(
            claims.model_dump(),
            self.issuer_key,
            algorithm="EdDSA",
            headers={"kid": "local-issuer", "typ": "antonlayer-intent+jwt"},
        )

    def check_intent(self, tx, session_id, principal_id, context):
        """Check issuer-authenticated goal. Never use labels or decoded-only JWTs."""
        if not tx.intent_token:
            return "missing" if context.intent_required else "unavailable"
        try:
            claims = IntentClaims.model_validate(
                self._decode(tx.intent_token, mandate=True, now_ms=context.now_ms, intent=True)
            )
        except jwt.ExpiredSignatureError:
            return "expired"
        except (jwt.InvalidTokenError, ValidationError, ValueError, TypeError, KeyError):
            return "invalid"
        if (
            claims.sub != principal_id
            or claims.session_id != session_id
            or claims.agent_id != tx.agent_id
            or claims.jti != context.active_intent_id
        ):
            return "invalid"
        if claims.jti in context.used_intents:
            return "replayed"
        if (
            claims.payee_id != tx.payee_id
            or claims.amount_minor != tx.amount_minor
            or claims.currency != tx.currency
        ):
            return "mismatch"
        return "matched"

    def sign_request(self, tx: Transaction, session_id: str, principal_id: str, now_ms: int) -> str:
        now = now_ms // 1000
        claims = RequestClaims(
            iss=AGENT_ID,
            aud=AUDIENCE,
            sub=principal_id,
            jti=tx.nonce,
            iat=now,
            nbf=now,
            exp=now + 600,
            method="POST",
            path=f"/v1/sessions/{session_id}/payments/{tx.transaction_id}/execute",
            transaction_digest=digest_payment(tx, session_id, principal_id),
            mandate_digest=hashlib.sha256((tx.mandate_token or "").encode()).hexdigest(),
        )
        return jwt.encode(
            claims.model_dump(),
            self.agent_key,
            algorithm="EdDSA",
            headers={"kid": AGENT_ID, "typ": "antonlayer-request+jwt"},
        )

    def _decode(self, token: str, *, mandate: bool, now_ms: int, intent=False) -> dict:
        header = jwt.get_unverified_header(token)
        kid = "local-issuer" if mandate else AGENT_ID
        typ = "antonlayer-mandate+jwt" if mandate else "antonlayer-request+jwt"
        if intent:
            typ = "antonlayer-intent+jwt"
        if header.get("kid") != kid or header.get("typ") != typ:
            raise jwt.InvalidTokenError("Unrecognised key or token type")
        key = self.issuer_public_key if mandate else self.agent_public_key
        # Verify temporal claims against one explicit clock for reproducible tests/replay.
        claims = jwt.decode(
            token,
            key,
            algorithms=["EdDSA"],
            issuer=ISSUER if mandate else AGENT_ID,
            audience=AUDIENCE,
            options={
                "require": ["iss", "aud", "sub", "jti", "iat", "nbf", "exp"],
                "verify_exp": False,
                "verify_nbf": False,
                "verify_iat": False,
            },
        )
        for claim in ("iat", "nbf", "exp"):
            if type(claims[claim]) is not int:
                raise jwt.InvalidTokenError("Temporal claims must be integers")
        now = now_ms // 1000
        if claims["exp"] <= now:
            raise jwt.ExpiredSignatureError("Expired")
        if claims["nbf"] > now or claims["iat"] > now:
            raise jwt.ImmatureSignatureError("Not active")
        return claims

    def verify(
        self,
        tx: Transaction,
        session_id: str,
        principal_id: str,
        context: SecurityContext,
        *,
        automation_suspected: bool,
    ) -> Verification:
        result = Verification()
        suspected = (
            automation_suspected
            if context.delegation_required is None
            else context.delegation_required
        )
        required = (
            tx.delegated
            or suspected
            or tx.mandate_token
            or tx.request_token
            or context.intent_required
        )
        if not required:
            return result
        result.identity_status = "unverified"
        result.mandate_status = "missing"

        def fail(code, message, status, action="block", **evidence):
            result.override = action
            result.hard_failure = action in {"block", "hold"}
            result.mandate_status = status
            result.reasons = [Reason(code=code, message=message, evidence=evidence)]
            return result

        if not tx.request_token or not tx.mandate_token or not tx.agent_id:
            return fail(
                "DELEGATION_EVIDENCE_MISSING",
                "Principal approval and signed agent evidence are required before payment.",
                "missing",
                "step_up",
            )
        if tx.agent_id != AGENT_ID:
            result.identity_status = "invalid"
            return fail("AGENT_UNKNOWN", "The agent is not in the local registry.", "invalid")
        try:
            request = RequestClaims.model_validate(
                self._decode(tx.request_token, mandate=False, now_ms=context.now_ms)
            )
        except jwt.ExpiredSignatureError:
            return fail("REQUEST_EXPIRED", "The signed request has expired.", "invalid", "hold")
        except (jwt.InvalidTokenError, ValidationError, ValueError, TypeError):
            result.identity_status = "invalid"
            return fail(
                "REQUEST_SIGNATURE_INVALID", "The agent request could not be verified.", "invalid"
            )
        expected_digest = digest_payment(tx, session_id, principal_id)
        if (
            request.sub != principal_id
            or request.jti != tx.nonce
            or request.method != "POST"
            or request.path != f"/v1/sessions/{session_id}/payments/{tx.transaction_id}/execute"
            or not hmac.compare_digest(request.transaction_digest, expected_digest)
            or not hmac.compare_digest(
                request.mandate_digest,
                hashlib.sha256(tx.mandate_token.encode()).hexdigest(),
            )
        ):
            result.identity_status = "invalid"
            return fail(
                "REQUEST_BINDING_INVALID",
                "The signed request does not match this principal or payment.",
                "invalid",
            )
        result.identity_status = "verified"
        if tx.nonce in context.used_nonces:
            return fail("REQUEST_REPLAYED", "This agent request was already used.", "invalid")
        try:
            claims = self._decode(tx.mandate_token, mandate=True, now_ms=context.now_ms)
            mandate = MandateClaims.model_validate(claims)
        except jwt.ExpiredSignatureError:
            return fail(
                "MANDATE_EXPIRED", "The principal's mandate has expired.", "expired", "hold"
            )
        except ValidationError:
            return fail(
                "MANDATE_CONSTRAINT_UNSUPPORTED",
                "The signed mandate contains invalid or unsupported constraints.",
                "invalid",
                "hold",
            )
        except (jwt.InvalidTokenError, ValueError, TypeError):
            return fail(
                "MANDATE_SIGNATURE_INVALID",
                "The mandate signature could not be verified.",
                "invalid",
            )
        result.mandate_id = mandate.jti
        if mandate.sub != principal_id or mandate.agent_id != tx.agent_id:
            return fail(
                "MANDATE_BINDING_INVALID",
                "The mandate belongs to another principal or agent.",
                "invalid",
            )
        if mandate.jti in context.revoked:
            return fail("MANDATE_REVOKED", "The principal revoked this mandate.", "revoked")
        if tx.payee_id not in mandate.payee_ids:
            return fail(
                "MANDATE_PAYEE_OUT_OF_SCOPE",
                "This payee is outside the approved mandate.",
                "out_of_scope",
                payee_id=tx.payee_id,
            )
        if tx.currency != mandate.currency or tx.amount_minor > mandate.max_amount_minor:
            return fail(
                "MANDATE_AMOUNT_OUT_OF_SCOPE",
                "The payment exceeds the approved amount or currency.",
                "out_of_scope",
                amount_minor=tx.amount_minor,
                limit_minor=mandate.max_amount_minor,
            )
        spent = context.spent.get(mandate.jti, 0)
        if spent + tx.amount_minor > mandate.budget_minor:
            return fail(
                "MANDATE_BUDGET_EXCEEDED",
                "The payment would exceed the cumulative budget.",
                "out_of_scope",
                spent_minor=spent,
                budget_minor=mandate.budget_minor,
            )
        if context.counts.get(mandate.jti, 0) >= mandate.max_transactions:
            return fail(
                "MANDATE_FREQUENCY_EXCEEDED",
                "The approved payment frequency is exhausted.",
                "out_of_scope",
                limit=mandate.max_transactions,
            )
        result.mandate_status = "valid"
        intent = self.check_intent(tx, session_id, principal_id, context)
        if intent not in {"matched", "unavailable"}:
            result.override = "block" if intent in {"mismatch", "invalid", "replayed"} else "hold"
            result.hard_failure = True
            result.reasons = [
                Reason(
                    code=f"TASK_INTENT_{intent.upper()}",
                    message="The payment does not have a current matching task approval.",
                    evidence={"intent_status": intent},
                )
            ]
            return result
        result.reasons = [
            Reason(
                code="WITHIN_APPROVED_SCOPE",
                message="The signed request and principal mandate match this payment.",
                evidence={"payee_id": tx.payee_id, "limit_minor": mandate.max_amount_minor},
            )
        ]
        if intent == "matched":
            result.reasons.append(
                Reason(
                    code="TASK_INTENT_MATCHED",
                    message="The current signed task approval matches the exact payee, amount and currency.",
                )
            )
        return result

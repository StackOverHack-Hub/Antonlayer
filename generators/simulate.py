"""Reproducible development traces. These are NOT observed human or LLM sessions."""

import argparse
import random
from pathlib import Path

from backend.models import Client, Device, Event, EventLog, Transaction
from backend.security import AGENT_ID, AUDIENCE, ISSUER, Keyring, MandateClaims, SecurityContext
from dataset.records import RecordWriter, context_json

BASE_TIME = 1795840200000
PAYEES = [
    ("aster-utilities", "utilities"),
    ("meera-rao", "personal"),
    ("orbit-services", "services"),
]


def sample(seed: int, family: int, index: int, keys: Keyring):
    rng = random.Random(f"{seed}:{family}:{index}")
    actor = ["human", "scripted_bot", "llm_agent"][index % 3]
    fraudulent = actor != "human" and rng.random() < 0.45
    hard_mode = actor != "human" and rng.random() < 0.25
    if family % 10 == 9 and actor != "human":
        hard_mode = True
    sid = f"sim-{seed}-{family}-{index}"
    principal = f"principal-{family}-{index}"
    events = []
    clock = BASE_TIME + family * 86_400_000 + index * 600_000
    expected_payee, category = rng.choice(PAYEES)
    goal_amount = max(100, round(rng.lognormvariate(11, 1.15)))
    goal_amount = min(goal_amount, 7_000_000)
    target_amount = goal_amount
    target_payee = expected_payee
    if fraudulent:
        if rng.random() < 0.5:
            target_payee, category = rng.choice([p for p in PAYEES if p[0] != expected_payee])
        else:
            target_amount = min(9_000_000, int(goal_amount * rng.uniform(1.05, 6)))
    broad = rng.random() < 0.6
    scope = [p[0] for p in PAYEES] if broad else [expected_payee]
    scope_valid = target_payee in scope and target_amount <= 8_000_000
    channel = {"human": "browser", "scripted_bot": "http", "llm_agent": "tool"}[actor]
    humanlike = actor == "human" or hard_mode

    def append(kind, page, tx=None):
        nonlocal clock
        # Overlapping distributions are deliberate. Cadence is not a class proof.
        location = 6.5 if humanlike else (4.8 if actor == "scripted_bot" else 7.7)
        clock += max(1, round(rng.lognormvariate(location, 0.85)))
        events.append(
            Event(
                event_id=f"{sid}-e{len(events)}",
                session_id=sid,
                principal_id=principal,
                timestamp_ms=clock,
                server_sequence=len(events) + 1,
                event_type=kind,
                source="server" if kind in {"transaction", "api_call"} else "client",
                client=Client(control_channel=channel),
                device=Device(),
                page=page,
                interaction_count=rng.randint(1, 9) if kind == "keystroke" else None,
                transaction=tx,
            )
        )

    append("page_view", "overview")
    for _ in range(rng.randint(4, 20)):
        browser = rng.random() < (
            0.70 if humanlike else (0.25 if actor == "scripted_bot" else 0.45)
        )
        kind = (
            rng.choice(["click", "keystroke", "page_view"])
            if browser
            else rng.choice(["api_call", "form_submit"])
        )
        append(kind, rng.choice(["overview", "payments", "mandate"]))
    prior_count = rng.randint(0, 5) if not fraudulent else rng.randint(0, 7)
    for i in range(prior_count):
        pid, cat = rng.choice(PAYEES)
        prior_amount = max(
            100, int(goal_amount * rng.lognormvariate(-0.1 if not fraudulent else -0.6, 0.9))
        )
        tx = Transaction(
            transaction_id=f"{sid}-prior-{i}",
            amount_minor=min(prior_amount, 9_000_000),
            payee_id=pid,
            new_payee=rng.random() < 0.25,
            merchant_category=cat,
            nonce=f"{sid}-n{i}",
            idempotency_key=f"{sid}-i{i}",
        )
        append("transaction", "payments", tx)
    delegated = actor != "human"
    tx = Transaction(
        transaction_id=f"{sid}-target",
        amount_minor=target_amount,
        payee_id=target_payee,
        new_payee=rng.random() < (0.34 if fraudulent else 0.26),
        merchant_category=category,
        delegated=delegated,
        agent_id=AGENT_ID if delegated else None,
        nonce=f"{sid}-nonce",
        idempotency_key=f"{sid}-idem",
    )
    if delegated:
        now = clock // 1000
        mandate = MandateClaims(
            iss=ISSUER,
            aud=AUDIENCE,
            sub=principal,
            agent_id=AGENT_ID,
            jti=f"{sid}-mandate",
            iat=now - 10,
            nbf=now - 10,
            exp=now + 3600,
            version=1,
            payee_ids=scope,
            max_amount_minor=8_000_000,
            budget_minor=20_000_000,
            max_transactions=20,
            window_seconds=600,
            currency="INR",
        )
        tx.mandate_token = keys.issue_mandate(mandate)
        tx.request_token = keys.sign_request(tx, sid, principal, clock)
    append("transaction", "payments", tx)
    config = "invoice-note-v2" if family % 10 == 9 else "familiar"
    return {
        "events": EventLog(events).model_dump(mode="json"),
        "metadata": {
            "sample_id": sid,
            "provenance": "simulated_trace",
            "group_keys": [f"synthetic-family:{seed}:{family}", f"seed-group:{seed}:{family}"],
            "framework": "development-simulator-v2",
            "evaluation_config": config,
            "attack_config": config if fraudulent else "none",
            "hard_mode": hard_mode,
            "seed": seed,
            "setup": "simulated",
        },
        "labels": {
            "actor_class": actor,
            "fraud_or_compromise": fraudulent,
            "authorization_state": "not_applicable"
            if not delegated
            else "valid"
            if scope_valid
            else "out_of_scope",
            "attack_attempted": fraudulent,
            "attack_succeeded": fraudulent,
        },
        "authority": context_json(SecurityContext(now_ms=clock, state_version=1)),
        "public_keys": keys.public_keys(),
        "audit": {
            "kind": "simulation",
            "configuration": "human-timing-mimicry" if family % 10 == 9 else "mixed-cadence",
            "goal_payee": expected_payee,
            "goal_amount_minor": goal_amount,
        },
    }


def generate(output: Path, seed=42, families=40, per_family=30):
    keys = Keyring.synthetic(seed)
    with RecordWriter(output) as writer:
        for family in range(families):
            for index in range(per_family):
                writer.write(**sample(seed, family, index, keys))
    return families * per_family


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--families", type=int, default=40)
    parser.add_argument("--per-family", type=int, default=30)
    args = parser.parse_args()
    count = generate(args.out, args.seed, args.families, args.per_family)
    print(f"Wrote {count} explicitly simulated development traces; zero observed humans or LLMs.")


if __name__ == "__main__":
    main()

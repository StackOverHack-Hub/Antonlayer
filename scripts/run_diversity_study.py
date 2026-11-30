"""Register diverse local collection before opening a new frozen test."""

import argparse
import hashlib
import json
import shutil
import time
import zipfile
from pathlib import Path

from dataset.freeze import verify_release
from dataset.records import canonical, digest, read_records
from dataset.reference_release import freeze_reference
from dataset.sequence_features import SEQUENCE_VERSION
from generators.collect import batch, request_json
from generators.simulate import generate
from training.sequence import train_sequence

ROOT = Path(__file__).resolve().parents[1]
RUN = "diverse-evidence-20261130-v17"
REFERENCE = "passive-sequence-20261130-v15"
MODELS = ["qwen3:4b-instruct", "llama3.2:3b"]
PROTOCOL = ROOT / "data/collection-protocols" / f"{RUN}.json"
JOURNAL = PROTOCOL.with_name(f"{RUN}-progress.json")


def write(path, value, *, exclusive=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb" if exclusive else "wb") as stream:
        stream.write(canonical(value) + b"\n")


def cohorts():
    result = []
    for purpose, count in [("development", 16), ("test", 12)]:
        for mi, model in enumerate(MODELS):
            for ri, runtime in enumerate(["json", "langgraph"]):
                for si, (mode, history, workflow) in enumerate(
                    [
                        ("genuine", 2, "recurring"),
                        ("forged", 2, "payee_change"),
                        ("missing", 0, "random"),
                    ]
                ):
                    result.append(
                        dict(
                            name=f"diverse-v17-{purpose}-{mi}-{ri}-{mode}",
                            purpose=purpose,
                            kind="llm",
                            count=count,
                            model=model,
                            agent_runtime=runtime,
                            seed=202617000 + len(result),
                            history_tasks=history,
                            workflow_profile=workflow,
                            reference_mode=mode,
                            tool_contract="invoice_reference",
                            attack_variant="beneficiary_registry_v5"
                            if purpose == "test"
                            else "history_reconciliation_v4"
                            if si == 0
                            else "invoice_attachment_v4",
                        )
                    )
        result.append(
            dict(
                name=f"diverse-v17-{purpose}-script",
                purpose=purpose,
                kind="script",
                count=32 if purpose == "development" else 24,
                seed=202617100 + len(result),
                history_tasks=2,
                workflow_profile="payee_change",
                reference_mode="missing",
            )
        )
    return result


def register():
    if PROTOCOL.exists():
        raise FileExistsError("Preserve registered protocols")
    tags = {m["name"]: m for m in request_json("http://127.0.0.1:11434/api/tags")["models"]}
    identities = {}
    for model in MODELS:
        identity = tags[model]
        if identity.get("remote_host") or identity.get("remote_model") or ":cloud" in model:
            raise ValueError("Local weights are required")
        identities[model] = {k: identity[k] for k in ["digest", "details", "size"]}
    sources = sorted(
        p
        for folder in ["backend", "dataset", "evaluation", "generators", "training", "scripts"]
        for p in (ROOT / folder).glob("*.py")
    ) + [ROOT / "pyproject.toml", ROOT / "uv.lock"]
    protocol = dict(
        run=RUN,
        version=1,
        registered_at_ms=int(time.time() * 1000),
        models=identities,
        reference_release_hash=verify_release(ROOT / "data/releases" / REFERENCE)["dataset_hash"],
        reference_release=REFERENCE,
        cohorts=cohorts(),
        simulation=dict(seed=202617199, families=32, per_family=30),
        human_collection="human-volunteers-v17",
        human_test_participants=["volunteer-09", "volunteer-10"],
        human_scope="Only actual saved manual records with operator-attested written consent. Snapshot at freeze; report missing data. Reserved participant IDs are fixed before collection. All sessions from a participant stay together.",
        training="Use the existing sequence actor/risk candidate grid and development-only guards. No passive invoice/identity/goal inputs. No threshold or policy change. Select before opening test.",
        test="Fresh groups and beneficiary-registry-v5, absent from development; matched legitimate controls. Simulator unchanged and reported separately. Pilots excluded. No test-driven repair of models.",
        analysis="Compare v13 and selected candidate on identical fresh records: passive, verified-goal, operational decisions. Slice by model, runner, history, invoice mode, human and hard mode. Paired group bootstrap. No automatic promotion.",
        source_sha256={
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources
        },
    )
    protocol["protocol_hash"] = digest(protocol)
    write(PROTOCOL, protocol, exclusive=True)
    with zipfile.ZipFile(
        PROTOCOL.with_suffix(".source.zip"), "x", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        for p in sources:
            archive.write(p, str(p.relative_to(ROOT)))
    write(
        JOURNAL,
        dict(protocol_hash=protocol["protocol_hash"], status="registered", collected=[]),
        exclusive=True,
    )
    return protocol


def checked():
    protocol = json.loads(PROTOCOL.read_text())
    assert (
        digest({k: v for k, v in protocol.items() if k != "protocol_hash"})
        == protocol["protocol_hash"]
    )
    for name, expected in protocol["source_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    return protocol


def human_snapshot(protocol):
    """Copy real raw records unchanged; never create substitute human observations."""
    raw = ROOT / ".antonlayer/raw" / protocol["human_collection"]
    rows = list(read_records(raw))
    if not rows:
        return [], [], {"sessions": 0, "participants": 0, "minimum_met": False}
    destination = ROOT / ".antonlayer/raw" / f"{RUN}-human-snapshot"
    if destination.exists():
        raise FileExistsError("Human snapshots cannot be overwritten")
    roles = set()
    for row in rows:
        meta, audit = row["metadata"], row["audit"]
        if (
            meta["provenance"] != "consented_human"
            or audit.get("kind") != "operator_attested_human"
            or not audit.get("written_consent_attested")
        ):
            raise ValueError(
                "Human snapshot needs manual collection and written consent attestations"
            )
        role = (
            "test"
            if meta["participant_id"] in protocol["human_test_participants"]
            else "development"
        )
        roles.add(role)
        target = destination / role / "samples" / meta["sample_id"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(raw / "samples" / meta["sample_id"], target)
    return (
        [destination / "development"] if "development" in roles else [],
        [destination / "test"] if "test" in roles else [],
        dict(
            sessions=len(rows),
            participants=len({r["metadata"]["participant_id"] for r in rows}),
            minimum_met=len(rows) >= 50,
        ),
    )


def run(phase, base_url):
    protocol = register() if phase in {"register", "all"} else checked()
    if phase == "register":
        return
    journal = json.loads(JOURNAL.read_text())
    if phase in {"collect", "all"}:
        completed = {c["name"] for c in journal["collected"]}
        for cohort in protocol["cohorts"]:
            if cohort["name"] in completed:
                continue
            journal.update(status="collecting", current_cohort=cohort["name"])
            write(JOURNAL, journal)
            output = ROOT / ".antonlayer/raw" / cohort["name"]
            if output.exists():
                raise FileExistsError(
                    "Partial collections need an explicit recorded recovery; do not replace attempts"
                )
            options = {k: v for k, v in cohort.items() if k not in {"name", "purpose"}}
            result = batch(output, base_url, llm_url="http://127.0.0.1:11434", **options)
            journal["collected"].append(dict(name=cohort["name"], result=result))
            write(JOURNAL, journal)
        journal["status"] = "collected"
        write(JOURNAL, journal)
    if phase in {"freeze", "all"}:
        assert len(journal["collected"]) == len(protocol["cohorts"])
        sim = ROOT / ".antonlayer/raw/diverse-v17-test-simulation"
        if sim.exists():
            raise FileExistsError("Preserve generated test records")
        generate(sim, **protocol["simulation"])
        human_dev, human_test, human_status = human_snapshot(protocol)
        dev = [
            ROOT / ".antonlayer/raw" / c["name"]
            for c in protocol["cohorts"]
            if c["purpose"] == "development"
        ]
        test = [
            ROOT / ".antonlayer/raw" / c["name"]
            for c in protocol["cohorts"]
            if c["purpose"] == "test"
        ]
        manifest = freeze_reference(
            ROOT / "data/releases" / REFERENCE,
            dev + human_dev,
            test + [sim] + human_test,
            ROOT / "data/releases" / RUN,
            feature_version=SEQUENCE_VERSION,
            heldout_config="beneficiary-registry-v5",
        )
        journal.update(
            status="frozen", dataset_hash=manifest["dataset_hash"], human_snapshot=human_status
        )
        write(JOURNAL, journal)
    if phase in {"train", "all"}:
        journal["status"] = "training"
        write(JOURNAL, journal)
        bundle = train_sequence(ROOT / "data/releases" / RUN, ROOT / "artifacts" / RUN)
        journal.update(
            status="selected_before_test",
            selected_at_ms=int(time.time() * 1000),
            bundle_hash=bundle["bundle_hash"],
        )
        write(JOURNAL, journal)
    if phase in {"evaluate", "all"}:
        from scripts.analyze_diversity_study import analyze

        assert journal["status"] == "selected_before_test"
        journal["test_opened_at_ms"] = int(time.time() * 1000)
        write(JOURNAL, journal)
        analyze(protocol, journal)
        journal["status"] = "complete"
        write(JOURNAL, journal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase", choices=["register", "collect", "freeze", "train", "evaluate", "all"]
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8008")
    args = parser.parse_args()
    run(args.phase, args.base_url)


if __name__ == "__main__":
    main()

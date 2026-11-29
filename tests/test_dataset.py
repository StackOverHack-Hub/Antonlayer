import json
from copy import deepcopy

import pytest

from backend.models import EventLog
from backend.security import Keyring
from dataset.features import ACTOR_FEATURES, RISK_FEATURES, extract
from dataset.freeze import PARTITIONS, freeze, load_partition, verify_release
from dataset.records import RecordWriter
from generators.simulate import generate, sample


def test_feature_contract_excludes_identity_metadata_and_future_events():
    record = sample(42, 0, 0, Keyring.synthetic(42))
    events = record["events"]
    baseline = extract(EventLog.model_validate(events))
    modified = deepcopy(events)
    for e in modified:
        e["session_id"] = "renamed-session"
        e["principal_id"] = "renamed-principal"
        e["event_id"] = "changed-" + e["event_id"]
        e["timestamp_ms"] += 999999
        e["client"]["control_channel"] = "tool"
        e["device"]["browser"] = "DO NOT LEARN THIS LABEL"
    assert extract(EventLog.model_validate(modified)) == baseline
    extra = {
        **deepcopy(modified[-1]),
        "transaction": None,
        "event_type": "keystroke",
        "event_id": "future-event",
        "interaction_count": 9999,
        "server_sequence": modified[-1]["server_sequence"] + 1,
        "timestamp_ms": modified[-1]["timestamp_ms"] + 1,
    }
    assert extract(EventLog.model_validate(modified + [extra])) == baseline
    assert set(ACTOR_FEATURES + RISK_FEATURES) == set(baseline)
    assert not any("channel" in c for c in ACTOR_FEATURES + RISK_FEATURES)


def test_groups_and_heldout_configuration_are_frozen(frozen_dataset):
    manifest = verify_release(frozen_dataset)
    seen_groups = {}
    for partition in PARTITIONS:
        for row in load_partition(frozen_dataset, partition):
            gid = row["metadata"]["group_id"]
            assert gid not in seen_groups or seen_groups[gid] == partition
            seen_groups[gid] = partition
            if row["metadata"]["evaluation_config"] == manifest["heldout_config"]:
                assert partition == "test"
    assert manifest["observed_human_sessions"] == 0
    assert manifest["observed_primary_sessions"] == 0
    assert manifest["competition_data_gate_passed"] is False
    assert set(manifest["counts"]) == set(PARTITIONS)


def test_freeze_does_not_overwrite_release(frozen_dataset):
    with pytest.raises(FileExistsError):
        freeze([], frozen_dataset)


def test_raw_checksum_and_failed_writer_cleanup(tmp_path):
    raw = tmp_path / "raw"
    generate(raw, seed=42, families=1, per_family=1)
    folder = next((raw / "samples").iterdir())
    path = folder / "events.json"
    value = json.loads(path.read_text())
    value[0]["page"] = "changed"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="Modified raw sample"):
        with RecordWriter(raw):
            pass
    assert not (raw / ".writer.lock").exists()


def test_human_provenance_needs_consent_and_observed_setup(tmp_path):
    record = sample(42, 0, 0, Keyring.synthetic(42))
    record["metadata"].update(provenance="consented_human")
    with RecordWriter(tmp_path) as writer:
        with pytest.raises(ValueError, match="consent"):
            writer.write(**record)


def test_renamed_trace_duplicates_are_rejected(tmp_path):
    keys = Keyring.synthetic(42)
    first = sample(42, 0, 0, keys)
    second = deepcopy(first)
    second["metadata"]["sample_id"] = "renamed-copy"
    for event in second["events"]:
        event["session_id"] = "renamed-session"
        event["event_id"] = "renamed-" + event["event_id"]
    with RecordWriter(tmp_path / "raw") as writer:
        writer.write(**first)
        writer.write(**second)
    with pytest.raises(ValueError, match="behavioural"):
        freeze([tmp_path / "raw"], tmp_path / "release")


def test_observed_setup_has_no_fabricated_cadence(client):
    response = client.post("/v1/sessions", json={"mode": "agent", "setup": "observed"})
    assert response.status_code == 201
    state = response.json()
    assert len(state["events"]) == 1
    assert state["events"][0]["page"] == "session_start"
    assert state["setup"] == "observed"
    assert state["data_provenance"] == "observed_local_interactions"
    snapshot = client.get(f"/v1/sessions/{state['session_id']}/collection-snapshot").json()
    assert snapshot["events"] == state["events"]
    assert set(snapshot["public_keys"]) == {"issuer", "agent"}
    assert all("PRIVATE" not in v for v in snapshot["public_keys"].values())

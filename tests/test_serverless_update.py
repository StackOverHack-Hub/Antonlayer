"""Deployment access changes retain pairing and require an explicit apply."""

import importlib.util
import json
import sys
import types
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy/serverless/update.py"


@pytest.fixture
def update_environment(tmp_path, monkeypatch):
    access = {
        "public_origin": "https://workspace.example.com",
        "demo_login": False,
        "cookie_key": "unit-key",
    }
    variables = {
        "ANTONLAYER_HOSTED_ACCESS": json.dumps(access),
        "ANTONLAYER_WORKER_KEY": "unit-existing-worker-key",
        "ANTONLAYER_WORKER_TABLE": "unit-existing-table",
    }
    clients = {name: MagicMock() for name in ("sts", "freetier", "lambda", "s3", "cloudfront")}
    clients["sts"].get_caller_identity.return_value = {"Account": "unit-account"}
    clients["freetier"].get_account_plan_state.return_value = {
        "accountPlanType": "FREE",
        "accountPlanStatus": "ACTIVE",
    }
    clients["lambda"].get_function_configuration.return_value = {
        "Environment": {"Variables": variables}
    }
    session = MagicMock()
    session.client.side_effect = lambda name, **_: clients[name]
    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(Session=lambda **_: session))
    spec = importlib.util.spec_from_file_location("unit_serverless_update", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)
    private = {"access": access.copy(), "worker_key": variables["ANTONLAYER_WORKER_KEY"]}
    Path("deploy-private.json").write_text(json.dumps(private))
    Path("deployment.json").write_text(
        json.dumps(
            {
                "function": "unit-gateway",
                "site_bucket": "unit-bucket",
                "distribution_id": "unit-distribution",
            }
        )
    )
    with zipfile.ZipFile("site.zip", "w") as archive:
        archive.writestr("index.html", "unit page")
    return module, clients, variables


@pytest.mark.parametrize(
    "option,expected", [("--demo-login", True), ("--private-login", False), (None, None)]
)
def test_explicit_access_change_preserves_origin_and_pairing(
    update_environment, monkeypatch, option, expected
):
    module, clients, variables = update_environment
    args = ["update.py", "--expected-account", "unit-account", "--apply"]
    monkeypatch.setattr(sys, "argv", args + ([option] if option else []))
    module.main()
    functions = clients["lambda"]
    if expected is None:
        functions.update_function_configuration.assert_not_called()
    else:
        changed = functions.update_function_configuration.call_args.kwargs["Environment"][
            "Variables"
        ]
        original_access = json.loads(variables["ANTONLAYER_HOSTED_ACCESS"])
        assert json.loads(changed["ANTONLAYER_HOSTED_ACCESS"]) == {
            **original_access,
            "demo_login": expected,
        }
        assert changed["ANTONLAYER_WORKER_KEY"] == variables["ANTONLAYER_WORKER_KEY"]
        assert changed["ANTONLAYER_WORKER_TABLE"] == variables["ANTONLAYER_WORKER_TABLE"]
        calls = [call[0] for call in functions.mock_calls]
        assert calls.index("update_function_code") < calls.index("update_function_configuration")
        assert (
            json.loads(Path("deploy-private.json").read_text())["access"]["demo_login"] is expected
        )
    functions.update_function_code.assert_called_once()


def test_demo_deployment_plan_does_not_change_access(update_environment, monkeypatch):
    module, clients, _ = update_environment
    monkeypatch.setattr(
        sys, "argv", ["update.py", "--expected-account", "unit-account", "--demo-login"]
    )
    before = Path("deploy-private.json").read_bytes()
    module.main()
    clients["lambda"].update_function_configuration.assert_not_called()
    clients["lambda"].update_function_code.assert_not_called()
    clients["s3"].upload_file.assert_not_called()
    assert Path("deploy-private.json").read_bytes() == before

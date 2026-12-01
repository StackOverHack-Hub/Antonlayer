import subprocess
import types

import pytest

from evaluation import benchmark


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("unit missing sysctl"),
        subprocess.CalledProcessError(1, "sysctl"),
        subprocess.TimeoutExpired("sysctl", 3),
    ],
)
def test_optional_cpu_metadata_cannot_fail_benchmarks(monkeypatch, error):
    monkeypatch.setattr(
        benchmark,
        "platform",
        types.SimpleNamespace(processor=lambda: "unit fallback CPU", system=lambda: "Darwin"),
    )

    def unavailable(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(benchmark.subprocess, "check_output", unavailable)
    assert benchmark.cpu_description() == "unit fallback CPU"

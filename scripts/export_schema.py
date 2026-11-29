import json
from pathlib import Path

from backend.models import Decision, EventLog


def main():
    destination = Path(__file__).resolve().parent.parent / "schemas"
    destination.mkdir(exist_ok=True)
    for name, model in [("session-events", EventLog), ("decision", Decision)]:
        path = destination / f"{name}.schema.json"
        path.write_text(json.dumps(model.model_json_schema(), indent=2) + "\n")
        print(path.relative_to(destination.parent))


if __name__ == "__main__":
    main()

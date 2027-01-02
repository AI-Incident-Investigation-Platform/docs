import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def main():
    schema = read("wire.schema.json")
    Draft202012Validator.check_schema(schema)

    def check(name, data, *, negative=False):
        if name not in schema["$defs"]:
            raise ValueError(f"Нет схемы {name}")
        validator = Draft202012Validator(
            {**schema, "$ref": f"#/$defs/{name}"}, format_checker=FormatChecker()
        )
        if negative:
            if validator.is_valid(data):
                raise ValueError(f"{name} приняла некорректный пример")
        else:
            validator.validate(data)

    examples = read("http.examples.json")
    for name in (
        "Start",
        "StartWithSkill",
        "Accepted",
        "Status",
        "Cancel",
        "Event",
        "Result",
        "Ack",
        "RunbookPage",
        "ReviewPage",
    ):
        check(name, examples[name])
    tools = read("mcp.examples.json")
    for name in ("search_logs", "query_prometheus", "get_trace"):
        pair = tools[name]
        if pair["call"]["name"] != name:
            raise ValueError(f"Неверное имя инструмента {name}")
        check(name, pair["call"]["arguments"])
        check("ToolResult", pair["structuredContent"])

    check("Start", {**examples["Start"], "skill_id": "extra"}, negative=True)
    check("Event", {**examples["Event"], "data": {}}, negative=True)
    check("Result", {**examples["Result"], "report": None}, negative=True)
    check("RunbookPage", {"items": []}, negative=True)
    args = tools["query_prometheus"]["call"]["arguments"]
    check("query_prometheus", {**args, "query_id": "raw"}, negative=True)
    print("HTTP, MCP и отрицательные примеры прошли проверку")


if __name__ == "__main__":
    main()

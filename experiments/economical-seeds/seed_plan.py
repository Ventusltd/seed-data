"""Choose a verified, bounded invocation contract or return what is missing."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from magnets import read_json
from seed_discover import BASE, DEFAULT, discover


def safe_url(value):
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not parsed.username


def supplied_values(values):
    result = {}
    for value in values:
        key, separator, provided = value.partition("=")
        if not separator or not key or not provided or key in result:
            raise ValueError("Inputs must be unique NAME=VALUE pairs")
        result[key] = provided
    return result


def valid_input(kind, value):
    if kind == "file":
        return Path(value).is_file()
    if kind == "ordinal":
        return bool(re.fullmatch(r"[0-9]{1,15}", value))
    if kind == "resource_url":
        return safe_url(value)
    if kind == "cartridge":
        return value in {"universe.json", "wafer.json"}
    raise ValueError(f"Unsupported contract input type: {kind}")


def plan(catalogue, routes, objective, supplied, explicit=None):
    text = objective.casefold()
    matched = [
        route for route in routes if (
            route["id"] == explicit if explicit is not None else
            all(any(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text) for phrase in group)
                for group in route["match"])
        )
    ]
    result = dict(objective=objective, ai_inference_calls=0, estate_payload_opened=False)
    if len(matched) != 1:
        result.update(status="ambiguous" if len(matched) > 1 else "investigate",
                      known_contracts=[route["id"] for route in matched])
        if not matched:
            result["candidates"] = discover(catalogue, objective, 3)["hits"]
            result["reason"] = "Catalogued similarity alone cannot establish a sufficient executable contract."
        return result

    route, = matched
    with closing(sqlite3.connect(catalogue.resolve().as_uri() + "?mode=ro", uri=True)) as database:
        record = database.execute("select title,status,locator from record where id=?", (route["id"],)).fetchone()
    if not record or not record[1].startswith("demonstrated"):
        result.update(status="investigate", reason="The route lacks a demonstrated record.")
        return result

    missing = [key for key in route["inputs"] if key not in supplied]
    invalid = [key for key, kind in route["inputs"].items()
               if key in supplied and not valid_input(kind, supplied[key])]
    extra = sorted(set(supplied) - set(route["inputs"]))
    result.update(instrument=route["id"], title=record[0], scope=route["scope"],
                  prior_evidence=record[2], missing=missing, invalid=invalid, unexpected=extra)
    if missing or invalid or extra:
        result["status"] = "supply_inputs"
    else:
        result.update(status="ready_for_checked_invocation", argv=[word.format(**supplied) for word in route["argv"]],
                      evidence_status="Execution still needs to verify this input and output.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("objective")
    parser.add_argument("--instrument", help="Explicit route ID when the wording is unfamiliar")
    parser.add_argument("--catalogue", type=Path, default=DEFAULT)
    parser.add_argument("--routes", type=Path, default=BASE / "routes.json")
    parser.add_argument("--provide", action="append", default=[])
    args = parser.parse_args()
    try:
        result = plan(args.catalogue, read_json(args.routes), args.objective, supplied_values(args.provide), args.instrument)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))

"""Index demonstrated instrument contracts and retrieve evidence only on request."""
import argparse
import hashlib
import json
import re
import sqlite3
import time
from collections import deque
from contextlib import closing
from pathlib import Path

from magnets import ROOT, read_json

BASE = ROOT / "economy"
DEFAULT = BASE / "discovery.sqlite"
STOP_WORDS = set("""
a about all also an and any are as at be by can could do does find for from get give
have how i in into is it me of on or our please show so some tell than that the their
them there these this through to use want was we what when where which who will with would you
""".split())

SCHEMA = """
create table record(
    id text primary key,
    title text not null,
    status text not null,
    observable text not null,
    locator text not null,
    contract text not null
);
create table dependency(
    owner text not null references record(id),
    component text not null references record(id),
    primary key(owner,component),
    check(owner<>component)
);
create virtual table objective_fts using fts5(id unindexed,title, observable, terms, status unindexed,
    tokenize='porter unicode61');
"""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def available_record(key, title, status, observable, locator, terms="", components=(), **details):
    return dict(id=key, title=title, status=status, observable=observable, locator=locator,
                terms=terms, components=list(components), **details)


def base_catalogue():
    return read_json(BASE / "catalogue.json")


def validate_record(record, workspace):
    required = ("id", "title", "status", "observable", "locator")
    if any(not isinstance(record.get(key), str) or not record[key].strip() for key in required):
        raise ValueError("An instrument needs an id, title, status, observable and evidence locator")
    locator = (workspace / record["locator"]).resolve()
    if not locator.is_relative_to(workspace.resolve()) or not locator.is_file():
        raise ValueError(f"Missing or outside-workspace evidence locator: {record['locator']}")
    stored = dict(record)
    stored.pop("digest", None)
    return dict(stored, digest=hashlib.sha256(canonical(stored).encode()).hexdigest())


def install(db, records, workspace=ROOT):
    records = [validate_record(record, workspace) for record in records]
    with db:
        for record in records:
            values = tuple(record[name] for name in ("id", "title", "status", "observable", "locator"))
            db.execute("insert into record values(?,?,?,?,?,?)", (*values, canonical(record)))
            db.execute("insert into objective_fts values(?,?,?,?,?)",
                       (record["id"], record["title"], record["observable"], record.get("terms", ""),
                        record["status"]))
        for record in records:
            db.executemany("insert into dependency values(?,?)",
                           ((record["id"], child) for child in record.get("components", [])))
        for record in records:
            cycle = db.execute("""with recursive inputs(id) as (
                   select component from dependency where owner = ?
                   union
                   select dependency.component from dependency join inputs on dependency.owner=inputs.id
               ) select 1 from inputs where id=?""", (record["id"], record["id"])).fetchone()
            if cycle:
                raise ValueError(f"Recursive dependency cycle at {record['id']}")


def initialize(path, inputs):
    with path.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(path)) as db:
            db.execute("pragma foreign_keys=on")
            db.executescript(SCHEMA)
            install(db, inputs)
    except Exception:
        path.unlink()
        raise


def obj_terms(objective):
    return sorted(set(re.findall(r"[^\W_]+", objective.casefold())) - STOP_WORDS)


def expand(db, roots, depth, cap):
    scheduled = deque((item, 0) for item in roots)
    visited = set()
    details = []
    while scheduled and len(details) < cap:
        key, level = scheduled.popleft()
        if key in visited:
            continue
        visited.add(key)
        contract, = db.execute("select contract from record where id=?", (key,)).fetchone()
        details.append(dict(level=level, instrument=json.loads(contract)))
        if level < depth:
            scheduled.extend((child, level+1) for child, in db.execute(
                "select component from dependency where owner=? order by component", (key,)))
    return details, any(k not in visited for k, _ in scheduled)


def discover(path, objective, top, depth=None, cap=10, verified_only=False):
    start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()
    terms = obj_terms(objective)
    result = dict(objective=objective, terms=terms, hits=[], expanded=[], expansion_budget_exhausted=False)
    if terms:
        query = " OR ".join(f'"{term}"' for term in terms)
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            db.execute("pragma query_only=on")
            rows = db.execute("""
              select r.id,r.title,r.status,r.observable,r.locator
              from objective_fts join record r on objective_fts.id=r.id
              where objective_fts match ? and (not ? or r.status like 'demonstrated%')
              order by bm25(objective_fts,0,5,2,1,0),
                       case when r.status like 'demonstrated%' then 0 else 1 end, r.id
              limit ?
            """, (query, verified_only, top)).fetchall()
            names = ("id", "title", "status", "observable", "locator")
            result["hits"] = [dict(zip(names, row)) for row in rows]
            if depth is not None:
                details, remaining = expand(db, [r[0] for r in rows], depth, cap)
                result.update(expanded=details, expansion_budget_exhausted=remaining)
    result["status"] = "candidate_matches" if result["hits"] else "no_indexed_match"
    result["metrics"] = dict(summary_rows=len(result["hits"]), detail_rows=len(result["expanded"]),
                             record_json_utf8_bytes=sum(len(canonical(row).encode())
                                 for row in result["hits"] + result["expanded"]),
                             estate_source_bytes_read=0, evidence_payload_bytes_read=0,
                             inference_calls=0, cpu_ms=(time.process_time_ns()-cpu_start)/1e6,
                             wall_ms=(time.perf_counter_ns()-start)/1e6)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", type=Path, default=DEFAULT)
    command = parser.add_subparsers(dest="command", required=True)
    build = command.add_parser("build", help="Read the existing small instrument receipts once")
    build.add_argument("--record", type=Path, action="append", default=[])
    register = command.add_parser("register", help="Append a new revision and its existing inputs")
    register.add_argument("record", type=Path, nargs="+")
    query = command.add_parser("find", help="Retrieve a few summaries for a human objective")
    query.add_argument("objective")
    query.add_argument("--top", type=int, default=3)
    query.add_argument("--expand-depth", type=int)
    query.add_argument("--max-details", type=int, default=8)
    query.add_argument("--demonstrated", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        start = time.perf_counter_ns()
        cpu_start = time.process_time_ns()
        records = list(base_catalogue()) + [read_json(path) for path in args.record]
        initialize(args.catalogue, records)
        print(json.dumps(dict(indexed=len(records), index_file_bytes=args.catalogue.stat().st_size,
                              wall_ms=(time.perf_counter_ns()-start)/1e6,
                              cpu_ms=(time.process_time_ns()-cpu_start)/1e6, inference_calls=0)))
    elif args.command == "register":
        with closing(sqlite3.connect(args.catalogue.resolve().as_uri()+"?mode=rw", uri=True)) as db:
            db.execute("pragma foreign_keys=on")
            install(db, [read_json(path) for path in args.record])
        print(json.dumps(dict(registered=len(args.record))))
    else:
        if args.top < 1 or args.max_details < 1 or (args.expand_depth is not None and args.expand_depth < 0):
            parser.error("Limits must be positive and expansion depth must be non-negative")
        result = discover(args.catalogue, args.objective, args.top, args.expand_depth, args.max_details,
                          args.demonstrated)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

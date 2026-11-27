"""Generate a small synthetic capture pair and read-only STARS witness inputs."""
import gc
import json
import sqlite3
import struct
from contextlib import closing
from pathlib import Path

from state_compare import git_blob
from teleprint_index import index

SCOPE = "https://example.invalid/history/"
MECHANISM = "https://example.invalid/overlay.js"
UNAVAILABLE = SCOPE + "unread.json"
CODE = b'const DATASET = "https://example.invalid/history/";\n'
RULE = "=" * 78


def create_capture(path, resources, generation, unread=()):
    assert all(isinstance(value, bytes) for value in resources.values())
    bodies = {key: value.decode("utf-8") for key, value in resources.items()}
    lengths = {url: len(body.encode("utf-16-le"))//2 for url, body in bodies.items()}
    content = [RULE, "THE SCREEN THIS CAME FROM", RULE, json.dumps({"generation":generation}),
               RULE, f"CONTENTS -- {len(bodies)} file(s), {sum(lengths.values())} characters", RULE]
    for n, url in enumerate(bodies, 1):
        content.append(f"{n}. {url}\n  {lengths[url]} chars · fixture")
    if unread:
        content.extend([RULE, f"NOT READ -- {len(unread)} resource(s)", RULE])
        content.extend(f"- {url}\n  Controlled refusal" for url in unread)
    for url, body in bodies.items():
        content.extend([RULE, "FILE: "+url, f"{lengths[url]} chars · fixture", RULE, body, ""])
    content.extend([RULE, "END OF TELEPRINT", RULE])
    path.write_text("\n".join(content), encoding="utf-8", newline="\n")


def make_fixture(directory: Path, alternate_mechanism=False):
    alternate = CODE+b"const CAP = 2;\n" if alternate_mechanism else CODE
    database = directory/"stars.sqlite"
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
          create table tablet(n integer,git_blob text unique,lines blob);
          create table line(n integer primary key,text blob);
          create table occurrence(repo text,commit_sha text,path text,tablet integer);
          create table commit_info(repo text,sha text,date text);
        """)
        db.execute("insert into line values(?,?)",(9,CODE))
        db.execute("insert into tablet values(?,?,?)",(7740,git_blob(CODE),struct.pack("<I",9)))
        db.execute("insert into occurrence values(?,?,?,?)",("fixture","ab"*20,"overlay.js",7740))
        db.execute("insert into commit_info values(?,?,?)",("fixture","ab"*20,"2026-01-01"))
        if alternate_mechanism:
            db.execute("insert into line values(?,?)",(10,alternate))
            db.execute("insert into tablet values(?,?,?)",(7741,git_blob(alternate),struct.pack("<I",10)))
            db.execute("insert into occurrence values(?,?,?,?)",("fixture","cd"*20,"overlay.js",7741))
        db.commit()
    before = directory/"before.txt"
    after = directory/"after.txt"
    first_idx = directory/"before.json"
    second_idx = directory/"after.json"
    common = {MECHANISM: CODE, SCOPE+"stable.json":b"[]"}
    create_capture(before, dict(common, **{SCOPE+"same-url.json":b"[1]", SCOPE+"before.json":b"[2]",
                                          UNAVAILABLE:b"[5]"}), "before-fixture")
    create_capture(after, dict(common, **{SCOPE+"same-url.json":b"[4]", SCOPE+"after.json":b"[3]", MECHANISM:alternate}),
                   "after-fixture", (UNAVAILABLE,))
    for target,capture in ((first_idx,before),(second_idx,after)):
        receipt = index(capture,database)
        # The retained pre-publication indexer leaves connection disposal to GC.
        gc.collect()
        receipt.pop("input",None)
        target.write_text(json.dumps(receipt),encoding="utf-8")
    return before, first_idx, after, second_idx, database


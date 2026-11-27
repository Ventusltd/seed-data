"""Verify tablet reconstruction and find exact cross-repository and historical bridges."""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from magnets import DB, ROOT, connect, file_sha, line_ids


def git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def inspect(db):
    lines = dict(db.execute("select n,text from line"))
    tablets = {}
    mismatches = []
    for number, expected, encoded in db.execute("select n,git_blob,lines from tablet"):
        ids = line_ids(encoded)
        actual = git_blob(b"".join(lines[n] for n in ids))
        tablets[number] = ids
        if actual != expected:
            mismatches.append([number, expected, actual])
    histories = defaultdict(dict)
    tablet_repos = defaultdict(set)
    for repo, commit, path, tablet, date in db.execute("""
        select o.repo,o.commit_sha,o.path,o.tablet,c.date from occurrence o
        left join commit_info c on c.repo=o.repo and c.sha=o.commit_sha
    """):
        tablet_repos[tablet].add(repo)
        if date:
            old = histories[(repo, path)].get(tablet)
            if old is None or (date, commit) < old:
                histories[(repo, path)][tablet] = (date, commit)
    changes = []
    for (repo, path), versions in histories.items():
        if len(versions) < 2:
            continue
        ordered = sorted(versions, key=lambda n: (datetime.fromisoformat(versions[n][0]), versions[n][1], n))
        start, end = ordered[0], ordered[-1]
        a, b = set(tablets[start]), set(tablets[end])
        changes.append(dict(repo=repo, path=path, first=[start, *versions[start]],
                            last=[end, *versions[end]], introduced=sorted(b-a)[:10],
                            absent=sorted(a-b)[:10], retained=len(a&b),
                            divergence=round(len(a^b)/max(1, len(a|b)), 4)))
    bridges = [[n, sorted(repos)] for n, repos in sorted(tablet_repos.items()) if len(repos) > 1]
    return dict(tablets_checked=len(tablets), mismatches=mismatches, exact_bridges=bridges,
                changed_paths=len(changes), change_witnesses=sorted(changes, key=lambda x:
                    (-x["divergence"], x["repo"], x["path"]))[:100])


def proof_provenance(db):
    witnesses = {}
    repo = ROOT / "sources/gridatlas"
    for path in sorted((repo / "atlas/modules").glob("*.js")):
        digest = git_blob(path.read_bytes())
        row = db.execute("select n from tablet where git_blob=?", (digest,)).fetchone()
        if not row:
            # Git's Windows checkout can convert LF to CRLF.
            digest = git_blob(path.read_bytes().replace(b"\r\n", b"\n"))
            row = db.execute("select n from tablet where git_blob=?", (digest,)).fetchone()
        ids = []
        source = None
        if row:
            ids = list(db.execute("""select t.name, t.element,e.family,t.first,t.last
                  from tablet_element t join element e on e.n=t.element
                  where t.tablet=? order by t.first""", row))
            source = db.execute("""select repo,commit_sha,path from occurrence where tablet=?
                order by (repo='Ventusltd/gridatlas') desc, commit_sha, path limit 1""", row).fetchone()
        witnesses[path.name] = dict(git_blob=digest, tablet=row[0] if row else None,
                                    source=source, elements=ids)
    return witnesses


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before = file_sha(args.db)
    with connect(args.db) as connection:
        results = inspect(connection)
        results["proof_modules"] = proof_provenance(connection)
    if file_sha(args.db) != before:
        raise RuntimeError("Original database changed during experiment")
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(dict(snapshot_sha256=before, **results), stream, indent=2)

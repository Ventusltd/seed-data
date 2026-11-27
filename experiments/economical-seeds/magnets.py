"""Search observable-effect cues across the complete pinned corpus."""
import argparse
import os
import hashlib
import json
import math
import re
import sqlite3
import struct
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("SEED_STARS_DB", "modular.sqlite"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def connect(path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.execute("pragma query_only=on")
    return connection


def file_sha(path):
    with path.open("rb") as stream:
        from functools import partial
        digest = hashlib.sha256()
        for chunk in iter(partial(stream.read, 1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def line_ids(blob):
    return [value for (value,) in struct.iter_unpack("<I", blob)]


def field(connection, objectives):
    patterns = [re.compile(s) for groups in objectives.values() for s in groups]
    vocabulary = re.compile("|".join(f"(?:{pattern.pattern})" for pattern in patterns))
    # Find each alternative's hits independently after the cheap union prefilter.
    def mask(value):
        value = value.lower()
        if not vocabulary.search(value):
            return 0
        return sum(1 << i for i, pattern in enumerate(patterns) if pattern.search(value))

    lines = {n: mask(raw.decode("utf-8", "replace")) for n, raw in
             connection.execute("select n,text from line")}
    placements = defaultdict(list)
    query = """select t.tablet,t.element,e.family,t.first,t.last,t.name,e.needs
               from tablet_element t join element e on t.element=e.n"""
    element_cues = {}
    for tablet, element, family, first, last, name, needs in connection.execute(query):
        if element not in element_cues:
            element_cues[element] = mask((name or "") + " " + (needs or ""))
        placements[tablet].append((element, family, first, last, name, needs))
    history = {}
    for tablet, total, repos, repo, path in connection.execute("""
          select tablet,count(*),count(distinct repo),min(repo),min(path)
          from occurrence group by tablet"""):
        history[tablet] = (total, repos)
    candidates = defaultdict(list)
    line_positions = 0
    for tablet, git_blob, blob in connection.execute("select n,git_blob,lines from tablet"):
        ids = line_ids(blob)
        line_positions += len(ids)
        masks = [lines[n] for n in ids]
        combined = 0
        for value in set(masks):
            combined |= value
        members = placements[tablet]
        for element, *_ in members:
            combined |= element_cues[element]
        for index, objective in enumerate(objectives):
            offset = index * 3
            if (combined >> offset) & 7 != 7:
                continue
            witnesses = [next((n for n, value in zip(ids, masks) if value & (1 << (offset + j))), None)
                         for j in range(3)]
            supporting = []
            for element, family, first, last, name, needs in members:
                if element_cues[element] & (7 << offset):
                    supporting.append([element, family, first, last, name, json.loads(needs or "[]")])
            occurrences, repos = history.get(tablet, (0, 0))
            features = [sum(n is not None for n in witnesses)/3,
                        min(len(supporting), 5)/5, min(repos, 4)/4]
            candidates[objective].append({
                "tablet": tablet, "git_blob": git_blob, "line_witnesses": witnesses,
                "elements": supporting[:12], "occurrences": occurrences,
                "repositories": repos, "features": features, "status": "inferred"})
    return candidates, line_positions


def rank(candidates, labels, limit):
    """Learn a regularized linear reranker from append-only usefulness labels."""
    import numpy as np
    known = {(objective, entry["git_blob"]): entry["features"]
             for objective, entries in candidates.items() for entry in entries}
    observed = {(e["objective"], e["git_blob"]): e["outcome"] for e in labels}
    training = [(known[key], outcome) for key, outcome in observed.items() if key in known]
    weights = np.array([0.50, 0.35, 0.15])
    if training:
        inputs = np.asarray([features for features, _ in training])
        outcomes = np.asarray([outcome for _, outcome in training])
        prior = 2 * np.eye(len(weights))
        weights = np.linalg.solve(inputs.T @ inputs + prior, inputs.T @ outcomes + prior @ weights)
    for objective, entries in candidates.items():
        for entry in entries:
            entry["score"] = round(float(weights @ entry["features"]), 6)
        candidates[objective] = sorted(entries, key=lambda e: (-e["score"], e["tablet"]))[:limit]
    return weights.tolist(), len(training)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--objectives", type=Path, default=ROOT / "objectives.json")
    parser.add_argument("--feedback", type=Path, default=ROOT / "feedback.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    objectives = read_json(args.objectives)
    if any(len(group) != 3 for group in objectives.values()):
        parser.error("Each objective needs three independent regular expressions")
    labels = [json.loads(line) for line in args.feedback.read_text(encoding="utf-8-sig").splitlines()
              if line.strip()] if args.feedback.exists() else []
    before = file_sha(args.db)
    with connect(args.db) as db:
        census = {table: db.execute(f"select count(*) from {table}").fetchone()[0] for table in
                  ("line", "tablet", "family", "element", "tablet_element", "occurrence",
                   "scan", "commit_info", "wander")}
        candidates, positions = field(db, objectives)
        totals = {objective: len(entries) for objective, entries in candidates.items()}
        weights, learned = rank(candidates, labels, args.limit)
        for entries in candidates.values():
            for entry in entries:
                entry["source"] = db.execute("""select repo,commit_sha,path from occurrence
                    where tablet=? order by repo,commit_sha,path limit 1""", (entry["tablet"],)).fetchone()
    if file_sha(args.db) != before:
        raise RuntimeError("Original database changed during experiment")
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(dict(snapshot_sha256=before, census=census, line_positions=positions,
                       candidate_counts=totals, training_examples=learned, weights=weights,
                       objectives=objectives, candidates=candidates), stream, indent=2)


if __name__ == "__main__":
    main()

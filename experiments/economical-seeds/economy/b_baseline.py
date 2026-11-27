"""Standalone counterfactual for the Experiment B provenance contract."""
import array
import hashlib
import json
import mmap
import re
import sqlite3
import sys
from contextlib import closing

HEADER = re.compile(rb"(?m)^={78}\nFILE: ([^\n]+)\n(\d+) chars [^\n]+\n={78}\n")
END = re.compile(rb"(?m)^={78}\nEND OF TELEPRINT\n={78}(?:\n|$)")
INDEX_COUNT = re.compile(rb"(?m)^CONTENTS -- (\d+) file\(s\), \d+ characters\n")


def get_source(capture, url, index_path):
    if index_path:
        catalog = index_path.read_bytes()
        index = json.loads(catalog)
        hits = [item for item in index["records"] if item["url"] == url]
        if len(hits) != 1:
            return None, len(catalog), "absent" if not hits else "ambiguous"
        item = hits[0]
        with capture.open("rb") as stream:
            stream.seek(item["byte_start"])
            body = stream.read(item["byte_length"])
        if hashlib.sha256(body).hexdigest() != item["text_sha256"]:
            return None, len(catalog) + len(body), "capture-drift"
        blob = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
        if blob != item["git_blob"]:
            return None, len(catalog) + len(body), "index-identity-drift"
        return body, len(catalog) + len(body), None

    with capture.open("rb") as stream:
        try:
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
                headers = list(HEADER.finditer(raw))
                counts = INDEX_COUNT.search(raw)
                end = END.search(raw, headers[-1].end()) if headers else None
                if not counts or len(headers) != int(counts[1]) or not end:
                    return None, len(raw), "bad-framing"
                hits = [i for i, match in enumerate(headers) if match[1].decode("utf-8") == url]
                if len(hits) != 1:
                    return None, len(raw), "absent" if not hits else "ambiguous"
                i = hits[0]
                cursor = headers[i]
                stop = headers[i + 1].start() if i + 1 < len(headers) else end.start()
                if raw[stop - 2:stop] != b"\n\n":
                    return None, len(raw), "bad-framing"
                body = raw[cursor.end():stop - 2]
                if len(body.decode("utf-8").encode("utf-16-le")) // 2 != int(cursor[2]):
                    return None, len(raw), "bad-framing"
                return body, len(raw), None
        except ValueError:
            return None, capture.stat().st_size, "bad-framing"


def source_audit(capture, url, database, index_path=None):
    body, read, failure = get_source(capture, url, index_path)
    if failure:
        return {"status": failure, "url": url}, read, 0
    size = len(body)
    digest = hashlib.sha256(body).hexdigest()
    blob_header = ("blob %d\0" % size).encode()
    git = hashlib.sha1(blob_header)
    git.update(body)
    identity = git.hexdigest()
    view = dict(status="unmatched", url=url, sha256=digest, git_blob=identity,
                tablet=None, occurrences=[])
    sql_calls = 0

    def count_query(_):
        nonlocal sql_calls
        sql_calls += 1

    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.set_trace_callback(count_query)
        row = db.execute("SELECT n, lines FROM tablet WHERE git_blob = ?", (identity,)).fetchone()
        if row is None:
            return view, read, sql_calls
        tablet, packed = row
        order = array.array("I")
        order.frombytes(packed)
        if order.itemsize != 4:
            raise RuntimeError("32-bit unsigned integers required")
        if sys.byteorder != "little":
            order.byteswap()
        unique = sorted(set(order))
        segments = {}
        for i in range(0, len(unique), 900):
            batch = unique[i:i + 900]
            marks = ",".join("?" for _ in batch)
            segments.update(db.execute("SELECT n, text FROM line WHERE n IN (" + marks + ")", batch))
        rebuilt = hashlib.sha256()
        rebuilt_git = hashlib.sha1(blob_header)
        reconstructed_length = 0
        for number in order:
            line = segments[number]
            reconstructed_length += len(line)
            rebuilt.update(line)
            rebuilt_git.update(line)
        if (reconstructed_length, rebuilt.hexdigest(), rebuilt_git.hexdigest()) != (size, digest, identity):
            raise ValueError("Historical tablet integrity mismatch")
        occurrences = list(db.execute("""
            SELECT o.repo, o.commit_sha, o.path, c.date
            FROM occurrence o LEFT JOIN commit_info c ON o.repo=c.repo AND o.commit_sha=c.sha
            WHERE o.tablet=? ORDER BY o.repo, o.commit_sha, o.path
        """, (tablet,)))
        view.update(status="byte-identical", tablet=tablet, occurrences=occurrences)
    return view, read, sql_calls

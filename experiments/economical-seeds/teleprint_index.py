"""Index a local GridAtlas teleprint and join exact text sections to Modular Star."""
import argparse
import hashlib
import json
import re
from contextlib import closing
from pathlib import Path

from history import git_blob
from magnets import DB, connect, file_sha, read_json

RULE = r"={78}\n"
CONTENTS = re.compile(RULE + r"CONTENTS -- (\d+) file\(s\), (\d+) characters\n" + RULE)
ITEM = re.compile(r"^ *(\d+)\. (.+)\n +(\d+) chars · (.+)$", re.M)
SECTION = re.compile(RULE + r"FILE: (.+)\n(\d+) chars · (.+)\n" + RULE)
MISSING = re.compile(RULE + r"NOT READ -- (\d+) resource\(s\)\n" + RULE)
LIVE = RULE + r"THE LIVE PAGE AS IT STOOD \(document.documentElement.outerHTML\)\n"
END = RULE + r"END OF TELEPRINT\n={78}(?:\n|$)"


def index(path, database):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    contents = CONTENTS.search(text)
    if not contents:
        raise ValueError("Missing contents index")
    first = SECTION.search(text, contents.end())
    if not first:
        raise ValueError("Missing file sections")
    expected = [(url, int(size), kind) for _, url, size, kind in ITEM.findall(
        text[contents.end():first.start()])]
    matches = list(SECTION.finditer(text, first.start()))
    end = re.search(END, text[matches[-1].end():])
    if not end or len(expected) != len(matches) or len(matches) != int(contents[1]):
        raise ValueError("Incomplete capture or unexpected framing")
    if sum(x[1] for x in expected) != int(contents[2]):
        raise ValueError("Index character total mismatch")
    end_offset = matches[-1].end() + end.start()
    missing = MISSING.search(text, contents.end(), first.start())
    missing_items = []
    if missing:
        live = re.search(LIVE, text[missing.end():first.start()])
        boundary = missing.end() + live.start() if live else first.start()
        missing_items = re.findall(r"^- (.+)\n +(.*)$", text[missing.end():boundary], re.M)
        if len(missing_items) != int(missing[1]):
            raise ValueError("Omission list count mismatch")
    state_block = re.search(RULE + r"THE SCREEN THIS CAME FROM\n" + RULE, text)
    state, _ = json.JSONDecoder().raw_decode(text[state_block.end():].lstrip())
    records = []
    previous_end = 0
    byte_end = 3 if raw.startswith(bytes.fromhex("efbbbf")) else 0
    with closing(connect(database)) as connection:
        for i, match in enumerate(matches):
            url, size, role = match.groups()
            finish = matches[i+1].start() if i+1 < len(matches) else end_offset
            section = text[match.end():finish]
            if (url, int(size), role.replace("shown in full", "in full")) != expected[i] or not section.endswith("\n\n"):
                raise ValueError(f"Index or boundary mismatch in section {i+1}")
            body = section[:-2]
            if len(body.encode("utf-16-le"))//2 != int(size):
                raise ValueError(f"Character count mismatch in section {i+1}")
            data = body.encode("utf-8")
            byte_start = byte_end + len(text[previous_end:match.end()].encode("utf-8"))
            byte_end = byte_start + len(data)
            previous_end = finish-2
            blob = git_blob(data)
            tablet = connection.execute("select n from tablet where git_blob=?", (blob,)).fetchone()
            records.append(dict(section=i+1, url=url, kind=role, utf16_units=int(size),
                                byte_start=byte_start, byte_length=len(data),
                                text_sha256=hashlib.sha256(data).hexdigest(), git_blob=blob,
                                tablet=tablet[0] if tablet else None))
    return dict(input=str(path), input_sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw),
                newline_count=text.count("\n"), database_sha256=file_sha(database),
                screen={k: state.get(k) for k in ("generation", "capturedAt", "viewport")},
                records=records, not_read=missing_items)


def retrieve(path, record):
    with path.open("rb") as stream:
        stream.seek(record["byte_start"])
        raw = stream.read(record["byte_length"])
    if hashlib.sha256(raw).hexdigest() != record["text_sha256"]:
        raise ValueError("Selected section content differs from the index")
    return raw


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--index", type=Path)
    modes.add_argument("--from-index", type=Path)
    parser.add_argument("--extract", help="Exact resource URL or a unique URL suffix")
    parser.add_argument("--output", type=Path, help="Destination for verified resource bytes")
    parser.add_argument("--find", default="rail|metro|tram")
    args = parser.parse_args()
    if args.from_index:
        if not args.extract or not args.output:
            parser.error("--from-index requires --extract and --output")
        receipt = read_json(args.from_index)
        selected = [r for r in receipt["records"] if r["url"].endswith(args.extract)]
        if len(selected) != 1:
            parser.error(f"Expected one resource match, found {len(selected)}")
        payload = retrieve(args.capture, selected[0])
        with args.output.open("xb") as stream:
            stream.write(payload)
        print(json.dumps(selected[0], indent=2))
        raise SystemExit(0)
    before = file_sha(DB)
    result = index(args.capture, DB)
    if result["database_sha256"] != before:
        raise ValueError("Database changed during indexing")
    with args.index.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    hits = [r for r in result["records"] if re.search(args.find, r["url"], re.I)]
    print(json.dumps(dict(bytes=result["bytes"], sections=len(result["records"]),
                          exact_tablets=sum(r["tablet"] is not None for r in result["records"]),
                          omissions=len(result["not_read"]), query=args.find, hits=hits), indent=2))

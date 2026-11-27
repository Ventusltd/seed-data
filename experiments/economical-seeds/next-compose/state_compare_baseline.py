"""Alternative indexed implementation of the same captured-state comparison."""
from contextlib import closing
import sqlite3

from state_compare import from_captures, open_capture
from economy.b_baseline import source_audit

SQL = """
with urls as (select url from b union select url from a),
states as (
 select urls.url, b.digest as before_sha256, a.digest as after_sha256,
        coalesce(b.unread,0) as before_unread, coalesce(a.unread,0) as after_unread,
        case
         when b.unread=1 or a.unread=1 then 'unread'
         when b.url is null then 'after_only'
         when a.url is null then 'before_only'
         when b.digest = a.digest then 'identical'
         else 'changed'
        end as status
 from urls left join b using(url) left join a using(url)
 where substr(urls.url,1,length(?))=?
)
select url,status,before_sha256,after_sha256,before_unread,after_unread from states order by url
"""


def classify_sql(before, after, scope):
    counts = dict(identical=0, changed=0, before_only=0, after_only=0, unread=0)
    outcomes = []
    with closing(sqlite3.connect(":memory:")) as con:
        for table, capture in (("b", before), ("a", after)):
            con.execute(f"create table {table}(url text primary key,digest text,unread int)")
            observed = [(url, r["text_sha256"], 0) for url, r in capture.records.items()]
            unread = [(url, None, 1) for url in capture.unavailable]
            con.executemany(f"insert into {table} values(?,?,?)", observed+unread)
        for url, status, a, b, unread_left, unread_right in con.execute(SQL, (scope,scope)):
            counts[status] += 1
            if status != "identical":
                outcomes.append(dict(url=url, status=status, before_sha256=a, after_sha256=b,
                                     before_unread=bool(unread_left), after_unread=bool(unread_right)))
    return counts, outcomes


def standalone(capture, url, db):
    return source_audit(capture.path, url, db, capture.index)


def compare(before_capture, before_index, after_capture, after_index, database, scope_prefix,
            mechanism_url=None, limit=2, byte_budget=1_000_000):
    before = open_capture(before_capture, before_index)
    after = open_capture(after_capture, after_index)
    return from_captures(before, after, database, scope_prefix, mechanism_url, limit, byte_budget,
                         compare_metadata=classify_sql, audit_source=standalone)


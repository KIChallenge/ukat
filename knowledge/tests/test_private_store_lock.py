"""Read paths must not keep a write lock on the shared private database.

Several backends (and worktrees) can share one private.sqlite. If a read left
the purge DELETE uncommitted, every other process got "database is locked",
e.g. when deleting the demo session on a chat switch.
"""
import sqlite3

import pytest

from sv_knowledge.private_store import PrivateStore

READS = {
    "drafts": lambda s: s.drafts("session-a"),
    "documents": lambda s: s.documents("session-a"),
    "document": lambda s: s.document("session-a", "doc_missing"),
    "get_draft": lambda s: s.get_draft("session-a", "d_missing"),
    "get_pdf": lambda s: s.get_pdf("session-a", "f_missing"),
    "persons": lambda s: s.persons("session-a"),
}


@pytest.mark.parametrize("read", READS.values(), ids=READS.keys())
def test_read_releases_write_lock_for_other_connections(tmp_path, read):
    path = tmp_path / "private.sqlite"
    store = PrivateStore(path)
    read(store)
    assert not store.conn.in_transaction
    other = sqlite3.connect(path, timeout=0)
    try:
        other.execute("BEGIN IMMEDIATE")  # raises "database is locked" if the read kept the lock
        other.execute("DELETE FROM drafts WHERE session=?", ("session-b",))
        other.commit()
    finally:
        other.close()
        store.conn.close()

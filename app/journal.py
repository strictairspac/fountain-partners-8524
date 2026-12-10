from app.errors import Conflict
from app.jsoncodec import digest, dump, integer, load, text


def append(db, actor, action, generation, details):
    return db.execute(
        "INSERT INTO journal(actor,action,generation,details) VALUES (?,?,?,?)",
        (actor, action, generation, dump(details)),
    ).lastrowid


def recent(db, after=0, limit=50):
    integer(after, "after")
    integer(limit, "limit", 1, 100)
    return [{**row, "details": load(row["details"])} for row in db.execute(
        "SELECT * FROM journal WHERE event>? ORDER BY event LIMIT ?", (after, limit))]


def stored(db, actor, key, action, payload):
    """命中幂等键时返回已存响应；键属其他内容时冲突；未命中返回 None。
    读事务内调用，使旧单重试可在不通过版本 CAS 的情况下读回原结果。"""
    key = text(key, "idempotency key", 96)
    identity = digest([action, payload])
    saved = db.execute("SELECT fingerprint,response FROM requests WHERE actor=? AND key=?",
                       (actor, key)).fetchone()
    if saved is None:
        return None, identity, key
    if saved["fingerprint"] != identity:
        raise Conflict("Idempotency key belongs to different content")
    return load(saved["response"]), identity, key

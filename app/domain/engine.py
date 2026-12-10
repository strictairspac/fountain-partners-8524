from collections import Counter

from .services import Job, matches


def evaluate(query, records, policy, context):
    job = Job.parse(query)
    results, dropped = [], Counter()
    for row in records:
        if row.get("kind") != "team":
            continue
        try:
            result, reason = matches(row, job, policy)
            if reason:
                dropped[reason] += 1
                continue
            direct, alternatives, start, free = result
            needs_loan = not direct
            item = {"id": row["id"], "certificate": row["certificate"], "begin_minute": start,
                    "minutes_left": free, "match": "direct" if direct else "approved_fixture",
                    "fixture_evidence": alternatives, "fixture_model": job.build,
                    "needs_fixture_loan": needs_loan, "preferred": not needs_loan,
                    "completed_at": start + job.minutes, "scope": job.district}
            results.append((-int(direct), start, -free, row["id"], item))
        except (KeyError, ValueError, TypeError):
            dropped["bad_vendor_record"] += 1
    results.sort(key=lambda item: item[:-1])
    return {"items": [item[-1] for item in results[:policy["limit"]]], "not_eligible": dict(dropped)}

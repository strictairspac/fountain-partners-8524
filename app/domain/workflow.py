from .services import Job, integer, label, matches


def apply(command, payload, records, policy, context):
    team = next((row for row in records if row.get("kind") == "team" and row["id"] == payload.get("team")), None)
    if team is None or integer(payload.get("revision"), "资料版次", 1, 10000000) != team["revision"]:
        raise ValueError("更新前请读取当前领班资料版次")
    edited = {**team, "revision": team["revision"] + 1}
    if command == "suspend_district":
        zone = label(payload.get("territory"), "服务区")
        if zone not in team["territories"] or zone in team["suspended"]:
            raise ValueError("服务区不能再次暂停")
        ticket = payload.get("ticket")
        if not isinstance(ticket, str) or not ticket.startswith("CITY-"):
            raise ValueError("需关联公园养护交接单")
        edited.update(suspended=[*team["suspended"], zone], ticket=ticket)
        return {"changes": [edited], "response": {"team": team["id"], "blocked_territory": zone, "ticket": ticket}}
    if command != "dispatch_service":
        raise ValueError("未知喷泉维护操作")
    ticket = payload.get("job_id")
    if not isinstance(ticket, str) or not ticket.startswith("JOB-") or any(row["id"] == ticket for row in records):
        raise ValueError("工单编号无效或已派发")
    request = payload.get("request")
    if not isinstance(request, dict):
        raise ValueError("派送须附完整需求")
    job = Job.parse(request)
    matched, reason = matches(team, job, policy)
    if reason:
        raise ValueError(f"当前无法派工 {reason}")
    edited["committed"] += job.minutes
    edited["earliest"] = matched[2] + job.minutes
    entry = {"id": ticket, "kind": "dispatch", "team": team["id"], "district": job.district,
             "begin": matched[2], "end": matched[2] + job.minutes, "certificate": team["certificate"]}
    return {"changes": [edited, entry], "response": entry}

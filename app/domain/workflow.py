from .services import Job, integer, label, matches


def _team(records, payload):
    team = next((row for row in records if row.get("kind") == "team" and row["id"] == payload.get("team")), None)
    if team is None or integer(payload.get("revision"), "资料版次", 1, 10000000) != team["revision"]:
        raise ValueError("更新前请读取当前领班资料版次")
    return team


def _warehouse(records):
    warehouse = next((row for row in records if row.get("kind") == "warehouse"), None)
    if warehouse is None:
        raise ValueError("库房未登记夹具库存")
    return warehouse


def apply(command, payload, records, policy, context):
    team = _team(records, payload)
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
    if command == "revoke_certificate":
        reason = payload.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("撤证须登记原因")
        if team.get("certificate_revoked"):
            raise ValueError("该队证书已撤回")
        edited["certificate_revoked"] = True
        edited["revocation_reason"] = reason.strip()
        # 只改队伍当前版次；既有派工单（借用结果）原样保留，重试不改换原结果。
        return {"changes": [edited],
                "response": {"team": team["id"], "certificate": team["certificate"], "revoked": True}}
    if command == "issue_fixture":
        job_id = payload.get("job_id")
        dispatch = next((row for row in records if row.get("kind") == "dispatch" and row["id"] == job_id), None)
        if dispatch is None:
            raise ValueError("签派回执不存在")
        if dispatch["team"] != team["id"]:
            raise ValueError("签派回执不属于该队伍")
        if team.get("certificate_revoked"):
            raise ValueError("撤证生效后不得签发该队的夹具")
        if not dispatch.get("needs_fixture_loan"):
            raise ValueError("直修免借：夹具留给夜洗")
        model = dispatch["fixture_model"]
        warehouse = _warehouse(records)
        stock = next((item for item in warehouse["fixtures"] if item["model"] == model), None)
        if stock is None or stock["on_hand"] <= 0:
            raise ValueError("该型号夹具已无库存")
        updated_warehouse = {**warehouse, "revision": warehouse["revision"] + 1,
                             "fixtures": [{**item, "on_hand": item["on_hand"] - 1}
                                          if item["model"] == model else item
                                          for item in warehouse["fixtures"]]}
        return {"changes": [updated_warehouse],
                "response": {"job_id": job_id, "team": team["id"], "fixture_model": model,
                             "on_hand_after": stock["on_hand"] - 1, "night_wash_minute": stock["night_wash_minute"]}}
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
    needs_loan = not matched[0]
    entry = {"id": ticket, "kind": "dispatch", "team": team["id"], "district": job.district,
             "begin": matched[2], "end": matched[2] + job.minutes, "certificate": team["certificate"],
             "fixture_model": job.build, "needs_fixture_loan": needs_loan}
    return {"changes": [edited, entry], "response": entry}

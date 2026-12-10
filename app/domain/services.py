from dataclasses import dataclass
import re


def label(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{2,36}", value):
        raise ValueError(f"{field}格式无效")
    return value.lower()


def integer(value, field, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{field}超出范围")
    return value


@dataclass(frozen=True)
class Job:
    district: str
    repair: str
    build: str
    minutes: int
    latest: int

    @classmethod
    def parse(cls, query):
        return cls(label(query.get("district"), "服务区"), label(query.get("repair"), "维护项目"),
                   label(query.get("edition"), "喷嘴构造"), integer(query.get("minutes"), "占用工时", 1, 240),
                   integer(query.get("latest"), "响应期限", 0, 10080))


def matches(row, job, policy):
    if job.district not in row["territories"] or job.district in row.get("suspended", []):
        return None, "territory"
    if job.repair not in row["repair"]:
        return None, "unsupported_repair"
    if row.get("certificate_revoked"):
        return None, "certificate_revoked"
    direct = job.build in row["editions"]
    compatible = set(row["editions"]) & set(policy["compatibility"].get(job.build, []))
    if not direct and not compatible:
        return None, "incompatible_fixture"
    # 数值字段在导入/发布时已按 integer() 校验，热路径直接比较以支撑千队并发查询。
    start = row["earliest"]
    free = row["available"] - row["committed"]
    if start + job.minutes > job.latest or free < job.minutes:
        return None, "capacity"
    completed_at = start + job.minutes
    # 资格口径：证书只要覆盖预计完工时刻即可，闭园顺延不影响在完工时仍持有效证的队伍。
    if row["certificate_until"] < completed_at:
        return None, "certificate"
    return (direct, sorted(compatible), start, free), None

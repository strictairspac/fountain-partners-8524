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
    if integer(row["certificate_until"], "资质到期", 0, 10080) < job.latest:
        return None, "certificate"
    direct = job.build in row["editions"]
    compatible = set(row["editions"]) & set(policy["compatibility"].get(job.build, []))
    if not direct and not compatible:
        return None, "incompatible_fixture"
    start = integer(row["earliest"], "最早空档", 0, 10080)
    free = integer(row["available"], "可用工时", 0, 480) - integer(row["committed"], "已派工时", 0, 480)
    if start + job.minutes > job.latest or free < job.minutes:
        return None, "capacity"
    return (direct, sorted(compatible), start, free), None

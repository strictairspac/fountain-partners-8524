# 石水公园·喷泉养护派工

公园维保台按喷嘴构型和接单空档派修水景。合格团队没有覆盖辖区或没有时间完工时，仍可查到合规的配套夹具接单方。

交接结果为带夹具兼容出处、可开工与预计完工时间的养护派工候选。

## 本地运行

使用 Python 3.11.2。应用只依赖标准库，SQLite 以 WAL 模式保存状态。
在新数据文件上运行演示。命令接受 JSON 文件，也可使用 `-` 从标准输入读取。

```sh
export CATALOG_DB=data/example.sqlite3
python3 -m app seed
python3 -m app demo
python3 -m app --actor demo-viewer --role viewer search examples/query.json
python3 -m app --actor demo-viewer --role viewer search examples/dirty-query.json
python3 -m app operate examples/operation.json --key sample-operation
python3 -m app --actor demo-viewer --role viewer search examples/after-query.json
python3 -m app deltas --limit 4
python3 -m unittest
```

正常样例首条结果为 `FT-JET`。异常样例命令报告结构化输入错误。
可在已配置 pytest 的测试环境中运行 `pytest -q`。

### 闭园顺延场景

四支直修队第 230 分钟完工、证书在第 240–243 分钟到期，闭园由 240 顺延到 244。
证书只须覆盖**预计完工时刻**，因此四队仍合格；检索首选免借夹具的直修队（`preferred=true`），
借用夹具队虽可早 20 分钟开池但列为备选。

```sh
python3 -m app --actor demo-viewer --role viewer search examples/scenario-query.json
```

业务操作经 `/v1/operate` 或 `operate` 子命令提交：

- `dispatch_service`：签派回执带 `fixture_model` 与 `needs_fixture_loan`。
- `revoke_certificate`：撤证生效后拒签该队新单，历史派工/借用回执原样保留。
- `issue_fixture`：库房凭回执型号发料；直修免借时拒发，把最后一副夹具留给夜洗；库存归零拒发。

旧单用同一 `Idempotency-Key` 重试时读回首次回执，即使携带的 `expected_generation` 已过期也不重新派工。
千队在册、4 路并发查询的单请求延迟在 30 毫秒内（按发布代次缓存已校验快照，发布即失效）。

## 业务流程

- 接公园喷嘴密封维修需求。
- 区分直接资质和可用夹具。
- 校验接单分钟与证书。
- 用故障交接单暂停一个辖区。
- 回读剩余养护候选。

## HTTP 服务

通过环境变量传入三枚不同、长度至少 24 位的 ASCII 令牌。
`viewer` 可查询和反馈，`editor` 可导入和预演，`publisher` 可发布、回滚和审计。
`CATALOG_DB` 指定本地 SQLite 文件。`CATALOG_PORT` 可覆盖 Compose 的宿主机端口。

```sh
export CATALOG_VIEWER_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
export CATALOG_EDITOR_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
export CATALOG_PUBLISHER_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
docker compose up --build -d
```

默认 Compose 端口为 19828，健康检查为 `/healthz`。本地可运行 `python3 -m app serve --seed`。
可用接口见 [HTTP 字段](docs/http.md)，上线与回滚规则见 [变更发布](docs/releases.md)。

## 目录结构

```text
app/                  Python 应用入口、命令和 HTTP 服务
  access.py           三角色授权与请求身份
  cli*.py             JSON 子命令、输入解析和错误退出
  http_api.py         ThreadingHTTPServer 与请求并发上限
  protocol.py         版本化 HTTP 路由及 JSON 请求边界
  db.py / schema.py   SQLite WAL 初始化、事务和表约束
  inventory.py        有序输入、软撤回与草稿快照
  postings.py         版本化倒排词项及增量更新
  releases.py         发布代次、校验与回滚
  release_checks.py   样例预演及校验签名
  search.py           请求读取固定代次并分发给领域引擎
  mutations.py        在同一事务内执行领域操作和重新发布
  feedback.py        曝光与反馈登记
  journal.py         幂等回执和审计事件
  domain/            本业务查询、写入规则与演示数据
    contracts.py    项目约定、演示数据和可用操作
    engine.py       在线检索、推荐或答案选择
    workflow.py     业务变更校验及生成记录变更
    services.py      查询和写入共用的业务规则
tests/               unittest 业务规则、并发、发布与端到端测试
examples/            正常查询、异常查询和上线操作 JSON
docs/                HTTP 合约和发布运行说明
Dockerfile           固定到 Python 3.11.2 的基础镜像
compose.yaml         API 服务和 SQLite 命名卷
requirements.txt     空依赖清单
pyproject.toml       工程元数据和可选 pytest 发现配置
```

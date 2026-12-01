# 商户退货入口实验流量保护数据与决策约定

业务回执含 `route-entry` 的结果、各阶段来源版本及隔离计数。

## 请求与状态

查询由 `POST /api/route-entry` 或 CLI 的 `route-entry` 命令接收。请求示例位于 `sample_data/request.json`。`at` 是观察时刻，接受带时区 ISO 8601。省略时采用服务器 UTC 当前时间。

每个来源版本为不可变快照。`replace` 全量替换，`delta` 依据 `expected` 指定的上一版本应用记录级修改。`operation=remove` 仅用于增量发布。`effective` 指定生效时间，多次操作同一时点时按提交顺序。撤销将旧版本重新激活，旧的发布活动和回执仍可查询。

`starts`（含）和 `ends`（不含）在版本内部限制单条记录的可见区间。无效区间、错误类型和重复 ID 会隔离。未明确允许部分发布时，存在隔离行会终止整个发布。

请求在同一个 SQLite 读快照内选取所有生效版本。各阶段回执记录直接上游的指纹，指纹由渠道、发布流水、来源内容、上游和当次阶段结果计算。

## 来源与业务规则

| 来源 | 字段（必填，问号为可选） | 使用方式 |
|---|---|---|
| `merchant_identity` | `shop` text, `merchant` text, `cohort` text, `enabled` flag | 将门店映射到主账户，屏蔽禁用或冲突归属。 |
| `launch_enrollment` | `surface` text, `cohort` text, `layer` text, `priority` integer, `weight` integer, `salt` text, `enabled` flag | 基于账户队列和页面查找可实验版本，拒绝超范围权重和配置。 |
| `mutex_buckets` | `layer` text, `active` flag, `salt_prefix` text | 按层选择唯一实验之后，以账户和固定盐分到组；维护单独的层暂停配置。 |
| `entry_exposures` | `exposure` text, `experiment` text, `group` text, `observed` instant, `shown` flag | 仅统计已展示、观察窗口内且组别一致的稳定曝光 ID。 |
| `imbalance_breaker` | `experiment` text, `minimum` integer, `threshold` decimal, `kill` flag | 达到最小样本后以二项方差标准化偏差，空样本或重复污染则保守回落。 |
| `health_rules` | `experiment` text, `scope` text, `policy` text, `updated` instant, `minimum` integer, `threshold` decimal, `kill` flag | 同一实验挂总部（`headquarters`）和门店（`store`）两份健康规则，按从严或最新策略形成唯一健康结论；触发时下一入口回落稳定入口。 |
| `return_route` | `experiment` text, `arm` text, `route` text, `enabled` flag | 在已通过健康规则保护的实验组内签发可用路由，否则返回原退货入口。 |

## 总部/门店双健康规则

每个实验在 `health_rules` 内最多有一条 `headquarters` 规则和一条 `store` 规则。`scope` 仅允许这两个取值，`policy` 仅允许 `strict`（从严）或 `latest`（最新）；同 scope 重复或同一实验两条规则策略不一致都视为配置冲突，保守回落，结论分别记为 `duplicate_scope_rule`、`policy_conflict`。

- **从严 `strict`**：任一在效规则给出非健康结论即回落稳定入口，宁可少放样本也要保护稳定入口。多条同时触发时按结论严重度（行政暂停/配置冲突 > 曝光污染 > 流量失衡 > 样本不足）确定首要触发规则，并列时总部优先、再按规则 id，结论与被采用规则可重复。
- **最新 `latest`**：只采用 `updated` 最新的规则裁决，旧规则不会长期压住流量；`updated` 并列时总部先于门店，再按 id 兜底。被最新规则放行即放行，旧规则的触发结论仍记录在证据中但不拦流量；最新规则自身触发则回落。

单条规则的健康判定复用二项方差标准化偏差：`kill=true` 或 `threshold<=0` 为 `administratively_paused`；样本未达 `minimum` 为 `insufficient_exposures`；曝光重复污染为 `polluted_exposures`；偏差超过 `threshold` 为 `traffic_imbalance`，否则 `healthy`。实验在观察时刻没有任何在效规则时结论为 `rule_missing`，同样保守回落。

## 输出

`status=served` 表示已完成裁决。业务空集仍返回一份回执。`result.items` 为按业务顺序选出的对象，`result.reasons` 逐项说明排除或降级。缺失生效版本时返回 `unavailable`，写入遇到过期的 `expected` 返回 HTTP 409。

`return_route` 的回执在 `result.health` 给出每个实验的最终健康结论，在 `result.health_evidence` 保留每条在效规则的完整依据（规则 id、scope、policy、updated、minimum、threshold、kill、各自 verdict 与 signal、`adopted` 标记），并在 `result.adopted_rule` 记录实际采用的规则 id。回落时 `result.entry` 为 `standard-return` 且 `experiment` 为空。裁决只依赖来源版本快照与请求的 `at`，重复执行得到相同放行/回落结论；之后发布、撤销或重启只影响新观察时刻的裁决，已写入 `decisions` 的回执按标识原样回查，不被改写。

样例中混入缺字段、空区间和同 ID 上下游冲突。查询使用干净的有效行，隔离内容可通过来源历史回查。

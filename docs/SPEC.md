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
| `return_route` | `experiment` text, `arm` text, `route` text, `enabled` flag | 在已通过保护的实验组内签发可用路由，否则返回原退货入口。 |

## 输出

`status=served` 表示已完成裁决。业务空集仍返回一份回执。`result.items` 为按业务顺序选出的对象，`result.reasons` 逐项说明排除或降级。缺失生效版本时返回 `unavailable`，写入遇到过期的 `expected` 返回 HTTP 409。

样例中混入缺字段、空区间和同 ID 上下游冲突。查询使用干净的有效行，隔离内容可通过来源历史回查。

# flow.json schema v2：业务场景与关系依据

在 [基础字段](evidence-format.md) 上扩展，设置 `schema_version=2`。保留原有仓库、代码快照、步骤/连线映射及复核要求；新增字段不替代 `evidence_ids`。本检查只校验引用、归属和已声明关系的一致性，真实调用契约、消息过滤和业务语义仍由 agent 阅读源码判断。

## 业务场景与泳道

```json
{
  "scope": {
    "domain": "还款与账务", "product_line": "标准金条", "channel": "App",
    "entry_kind": "request", "scenario_status": "resolved", "figure_role": "overview"
  },
  "navigation": {
    "source": {"kind": "wiki_hint", "wiki_id": 17766, "generated_on": "2026-11-15"},
    "relevant_candidates": ["xjd_repayment", "xjd_ledger"],
    "resolved_repositories": ["实际核实后的 org/repo"]
  }
}
```

以上 scope 合并到原有 request/entry/start/end/detail 中。`entry_kind=request/callback/message/scheduled/manual/unknown`；`scenario_status=resolved/unverified`。未确认时写明 product_line/channel 的未知情况，并用 scope.unknown_id 引用 unknowns，不猜产品线。`figure_role` 可为 overview/detail。

消息和定时入口必须增加 `scope.trigger={description, evidence_ids}`（例如消费者订阅或 Quartz 注册/任务入口依据）。无法取得注册证据时使用 `trigger.unknown_id`，不声称当前线上任务实际启用。

每个 participant 新增：

```json
{"kind":"service","repo_ids":["repo-main"],"identity":{"evidence_ids":["ev-service-definition"]}}
```

kind 为 service/module/external/datastore/queue；service/module 绑定已读取的 repo_ids，允许一个服务涉及多仓库。未知外部服务用 external，repo_ids 可为空，identity.unknown_id 说明身份不确定；已知接口名不等于已确定部署应用。身份依据可以是调用方的客户端配置或目标仓库的服务声明。

## 同步调用与返回

跨系统 sync 边必须有 call：

```json
{
  "protocol": "JSF",
  "contract": "com.example.AccountFacade#getAccount",
  "resolution": "expanded",
  "caller_evidence_ids": ["ev-call"],
  "target_identity_evidence_ids": ["ev-client-binding"],
  "provider_evidence_ids": ["ev-provider"]
}
```

- expanded：调用点属于来源泳道仓库，provider 依据属于目标泳道仓库；目标步骤是已展开 process 等类型。跨仓快照固定各自 commit，不宣称这些版本必定同时在线。
- boundary：仍需 caller_evidence_ids；使用 call.unknown_id 说明下游未展开或身份不明。target_identity_evidence_ids 有则记录，provider 不猜。
- 跨系统 return 边写 `request_edge` 指向原 sync 边，并对应反向参与方；不得把消息消费完成画成同步返回。
- 跨泳道的 flow 仅用于同仓模块展开，至少一方 kind=module 且仓库有交集。跨服务应显式使用 sync/async/return。

## 异步消息

async 边增加 message；不需要把消息平台独立成泳道时，用 deliver 直接表示生产者到消费者：

```json
{
  "stage":"deliver", "transport":"JMQ", "topic":"loan-success", "tag":"normal",
  "event":"LoanSucceeded", "producer_topic":"loan-success", "consumer_topic":"loan-success",
  "routing_status":"matched", "correlation":"loanId",
  "producer_evidence_ids":["ev-send"], "consumer_evidence_ids":["ev-handle"],
  "subscription_evidence_ids":["ev-subscribe"]
}
```

- publish：生产者到 kind=queue 泳道，需要来源仓库的 producer_evidence_ids。
- consume：queue 到消费者，需要目标仓库的 consumer_evidence_ids 和 subscription_evidence_ids。
- deliver：直接连接生产者和消费者，需要三类依据；已确认路由的 producer_topic/consumer_topic 必须一致，routing_status=matched。topic/tag/事件过滤由 agent 阅读双方原文核实；动态配置未核实时使用 message.unknown_id，不填 matched。
- 缺少 topic、event、订阅或下游实现时记录 message.unknown_id。已读取的发送点仍要有依据；不能因为未知项存在就补画不存在的内部处理。
- retry/idempotency/failure_handling 是可选对象 `{description,evidence_ids}`，只有代码支持才填写；不自动假定重试或幂等存在。
- tag、correlation 可为空，缺失是否影响连通性由 agent 判断；影响路由时必须标未知。代码常量需继续读定义，不能把不同常量名直接判为不同 topic。

## 配置驱动编排

schema v2 须有 orchestrations 数组，无则 `[]`。每项为：

```json
{
  "id":"orch-main", "entry_step":"step-entry", "order_status":"static",
  "selection_evidence_ids":["ev-selector"], "definition_evidence_ids":["ev-chain-config"],
  "node_evidence_ids":["ev-handler"], "ordered_step_ids":["step-a","step-b"]
}
```

static 仅表示目标 commit 中有依据的静态顺序，不证明线上配置生效；顺序需与图中连线一致。分支复杂时按已确认路径分别记录，不用单一数组声称所有分支全序。

动态顺序未取得时用 `order_status=unverified`、`unknown_id`、`ordered_step_ids=[]`，保留已知选择器和节点实现依据。不能使用文件顺序、命名序号替代定义。步骤可以用 orchestration_id 关联编排。

## 数据访问与归属

schema v2 须有 data_access 数组，无则 `[]`。每项为：

```json
{
  "id":"data-account", "step":"step-save", "entity":"Account",
  "operation":"write", "access_evidence_ids":["ev-save"],
  "owner_status":"confirmed", "owner_participant":"lane-account",
  "owner_evidence_ids":["ev-storage"]
}
```

operation 为 read/write/delete/forward。confirmed 需拥有方及其仓库的依据；实际 write/delete 步骤位于拥有方泳道。门面请求另一个服务更新数据，用 forward 表达该调用，实际写入在下游步骤。owner_status=unverified 时用 unknown_id，不根据 Wiki 数据归属提示强行确定。

## 主图与局部图

继续每次构建单页。主图和局部图各用独立目录，分别放 flow.json、完整 evidence 和 diagram.drawio，分别构建/复核。报告可用 `related_diagrams=[{label,folder,relation}]` 列出真实会话相对目录，不需要把局部细节都压入主图。确认文件存在后交付，不能只声明关联而没有产物。

## 兼容性

旧 schema v1 可验证和构建，但标题、报告和说明会标注“未执行 v2 关系检查”。新任务使用 schema v2。发布版本 v2 与 schema_version 是两套编号，后续技能迭代不必每次改变数据 schema。

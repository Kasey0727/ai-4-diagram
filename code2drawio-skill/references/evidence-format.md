# flow.json 基础字段与代码快照

本页说明继承自 schema v1 的基础字段。v2 新任务设置 schema_version=2，并按 [v2 关系格式](relations-v2.md) 增加业务场景、泳道身份、调用契约、消息、编排及数据归属字段。下列最小示例是兼容的旧版示例，不能代替完整的 v2 清单。

文件全部放在本次任务目录。流程参与方、步骤和连线 ID 直接对应单页 `.drawio` 的 ID。顶层 pool 不在 participants 中；步骤直接隶属于其泳道。

## 快照提取

先将实际 `xteam codebase file ... -b <完整SHA> -o json` 响应保存为 `evidence/response.json`。按真实响应结构指定字段（以下 `data.content` 仅为示例，不能猜平台字段）：

```bash
python3 scripts/capture_source.py output/evidence/response.json \
  --content-key data.content --output output/evidence/Order.java \
  --repo org/repo --commit <完整SHA> --path src/Order.java \
  --command 'xteam codebase file <id> src/Order.java -b <完整SHA> -o json'
```

输出原文与 `Order.java.source.json`。空 content 失败；原文不加行号、不改换行。元数据记录读取命令、仓库、commit、路径、时间与 hash。命令必须实际执行并与响应对应；脚本不会连接 XTeam 验证远端真实性，也不代替 agent 的语义复核。

## 最小数据示例

以下仅说明字段和关联，不是实际业务证据。用真实完整 SHA、代码、命令与业务图替换示例值；快照不存在时检查会失败。

```json
{
  "schema_version": 1,
  "scope": {
    "request": "分析库存查询实现",
    "entry": "OrderController.query",
    "start": "收到请求",
    "end": "返回库存结果",
    "detail": "standard",
    "requires_production": false
  },
  "repositories": [{
    "id": "repo-order",
    "name": "org/repo",
    "commit": "1111111111111111111111111111111111111111",
    "registration": "registered",
    "deployment": {"status": "unverified"},
    "configuration": {"status": "unverified"}
  }],
  "participants": [{
    "id": "lane-order", "label": "订单服务", "kind": "service",
    "basis": "应用定义与入口实现", "evidence_ids": ["ev-entry"]
  }],
  "steps": [
    {"id": "step-entry", "label": "接收请求", "participant": "lane-order", "type": "start", "evidence_ids": ["ev-entry"]},
    {"id": "step-return", "label": "返回结果", "participant": "lane-order", "type": "end", "evidence_ids": ["ev-entry"]}
  ],
  "edges": [{
    "id": "edge-return", "source": "step-entry", "target": "step-return",
    "kind": "flow", "evidence_ids": ["ev-entry"]
  }],
  "evidence": [{
    "id": "ev-entry", "repo_id": "repo-order",
    "commit": "1111111111111111111111111111111111111111",
    "path": "src/Order.java", "symbol": "OrderController.query",
    "source": "evidence/Order.java", "metadata": "evidence/Order.java.source.json",
    "snippet": "return result;"
  }],
  "unknowns": [],
  "omissions": ["省略日志输出"],
  "queries": [],
  "review": {"semantic": "completed", "visual": "pending"}
}
```

- `repositories`：包含实际读到的仓库名和完整 SHA；可附 `url`、`registration_reason`、`wiki_version`。Wiki 版本不是代码搜索索引版本。
- `deployment.status` 只允许 `unverified/verified`，verified 必须有 `basis` 说明实际部署组、环境和版本映射依据。`configuration.status` 只允许 `unverified/user_provided`；后者必须有用户提供的配置依据 `basis`，不声称平台自行核实了运行配置。
- `evidence`：snippet 必须在对应快照中，metadata 的仓库、commit、路径、hash 必须一致。需要行号时同时填写整数 `start_line/end_line`，检查器会核对片段；无法准确定位时省略两个字段。
- `participants/steps/edges`：有 `evidence_ids`，或 `unknown_id` 指向明确的未确认项。未知内容不能写成已确认事实。外部步骤用 `type=external`，必须有 unknown_id，label 应说明内部未展开。
- `unknowns` 条目为 `{id, reason}`；标注代码、配置或访问限制。运行配置未确认的条件仍可以有代码依据，两者不冲突。
- `edges.kind` 为 `flow/sync/async/return`；判断步骤 `type=decision` 必须有至少两个带 label 的出口。合并步骤可以引用多份依据。
- `queries`：每次读取和检索记录 `{tool, arguments, repo, ref, timestamp, status, summary}`；status 区分成功、空结果、权限错误、接口错误和超时。不在日志中保存凭证；不重复写入整份源码。
- `review.semantic=completed` 是 agent 的复核声明，脚本不能替代该过程；`visual=pending/completed/unavailable`，后两者需 `visual_note`。无法看 PNG 时填 unavailable 并说明能力缺失。

## 结果与手工编辑

构建器生成 `analysis.md`、`notes.json` 和 `provenance.json`。后者绑定图文件 hash 与流程分析 hash。PNG 复核完成后只改 `review.visual/visual_note`，执行 finalize_review.py，不必重复渲染。任何其他分析变更或图形变更均需重新构建。

HTML 手工编辑后，服务端仍保存 XML/SVG，同时显示代码依据待核实并更新报告状态；flow.json 保持上次分析。重新核实后由 agent 更新清单和图，再重新构建，不能靠修改状态字段掩盖变化。

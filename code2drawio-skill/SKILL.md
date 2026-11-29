---
name: code2drawio-skill
description: 根据用户指定范围，读取 XTeam 代码库的固定版本，生成带代码依据的可编辑 .drawio 竖向系统交互泳道图。用于理解接口、业务方法、消息消费或定时任务的现有实现；按用户要求控制详细程度，并明确生产部署、运行配置和外部实现的核实边界。
---

# 从现有代码生成系统交互泳道图（v1）

Agent 负责检索和理解代码、抽取流程及编写 XML；脚本负责代码快照/引用检查、图形校验、渲染和固定 HTML 交付。脚本不能证明语义理解正确。

## 环境与读取规范

- 在 XTeam 使用已有代码库读取工具。先读 [检索规范](references/code-analysis.md)，工具参数以该平台实测答复为依据；不要重复读取未变化的参考。
- 只按目标范围查询必要仓库。仓库后端读取权限与沙箱 git 权限不同；不要求 clone。登记仓库、同步仓库是额外写操作，当前绘图任务不包含这项授权。
- 每个仓库固定完整 commit 后，用 `codebase file -b <sha>` 读原文。搜索/callgraph 只做定位，不能把其行号和结论直接归为目标 commit 的证据。空返回、权限失败、超时分别记录，不推出代码不存在。
- 生产部署未核实、配置未核实分别说明；不能以默认分支或代码默认配置冒充线上事实。用户强制要求核实线上版本而无法取得依据时，请其补充版本，先停止该依赖部分。
- Python 3.9+；draw.io CLI 或无头 Chromium 用于渲染。无 CLI 时优先使用 `chrome-headless-shell`，可通过 `DRAWIO_CHROMIUM` 指定。需要访问 `viewer.diagrams.net`。PNG 只有经可用的图片理解能力读取后才能称为已复核。

## 执行流程

1. 提取业务范围、入口、起止边界和展示详细程度（未指定时为标准）。从用户指定或入口所在仓库开始；明确下游仓库后再扩展，不预先全库扫描。
2. 绑定各仓库 commit，沿相关调用读取实现和关键配置声明。捕获完整文件到输出目录的 `evidence/`，保留原始读取响应和查询结果摘要。按 [证据格式](references/evidence-format.md) 写 `output/flow.json`；可用 `capture_source.py` 从 JSON 响应提取原文并记录校验信息。
3. 进行语义复核：核对顺序、条件、异常、提前返回和异步边界。默认以系统/服务为泳道，Controller/Service/DAO 等内部层次留在同一服务；外部系统无法展开时明确标注。已知下游仓库可单独分析后连接，不把 JSF 上游查询当成下游解析。概括时保留影响结果的条件和边界。
4. 阅读 [泳道速查](references/swimlane-quickstart.md)，编写 `output/diagram.drawio`。黑白竖向相邻泳道、正交连线、判断分支统一出口。`flow.json` 中参与方、步骤、连线的 ID 直接对应 XML 单元 ID。特殊形状或复杂走线再读完整图形参考。
5. 执行一次构建，先检查代码依据和图中归属，再复用几何修正与单次 SVG/PNG 渲染：

   ```bash
   python3 scripts/build_code_preview.py output/flow.json output/diagram.drawio --title "业务实现流程" --review-png
   ```

   默认产物在原 `.drawio` 目录。标题会自动补充未核实状态；脚本生成 `analysis.md`、`notes.json`、`provenance.json`，固定 HTML 提供图和依据状态。可用 `--artifact-folder` 指定实际会话文件夹。`--svg` 只接受与最终 XML 对应的已导出 SVG。
6. 读取返回的 PNG，检查泳道、文字、走线、分支和截断。必要时改 XML/流程清单，再重新构建和检查；初稿后最多两轮自动视觉修正。`flow.json.review.visual` 填 `completed` 或 `unavailable`，如实记录说明。不要为更新复核记录再次渲染，执行：

   ```bash
   python3 scripts/finalize_review.py output/flow.json output/diagram.drawio
   ```

   该命令仅接受图形和代码来源均未变化的已构建产物；更新报告中的复核状态。单独检查用 `check_evidence.py flow.json --diagram diagram.drawio`。
7. 按 [XTeam 交付](references/xteam-delivery.md) 启动 `serve_code_preview.py`，给出预览卡、实际文件夹、SVG 和可编辑源文件位置。文档与代码不一致时，以读取的指定版本代码为准，记录差异。收到反馈时沿用版本与证据，仅重新检索受影响范围。

## 手工编辑边界

画布保存后可继续查看与获取文件，但文件 hash 与已核实图不一致时自动显示“手工修改，代码依据待重新核实”。保留原流程清单/报告作为上次分析依据；不要把手工修改自动算作已完成代码复核。

## 维护

本技能绘图资源复用当前 `text2drawio-skill`；源码分发关系见仓库 `package_code2drawio.py`。新版本必须递增 `VERSION` 并产出 `code2drawio-skill-vN.zip`，不覆盖已发布版本。尚待 XTeam 补测的能力列在检索和交付参考中，未实测能力不宣称已具备。

# 金条业务导航：仅在金条任务中按需读取

来源为用户提供的 `jintiao.md`，转述产品 Wiki 17766（2026-11-15 生成）。它是仓库候选与业务背景，不是当前代码、部署或调用关系证据。结构化候选见 assets/jintiao-domains.json；可执行 `route_business.py '<需求>'` 返回相关业务域，避免全空间扫描。

## 定位与消歧

1. 优先使用用户明确给出的入口与仓库；不因导航猜测而替换它。
2. 结合路由结果用 XTeam list/detail 解析完整仓库地址和登记状态；名称、简称、应用名不等于 org/repo。不能直接拼仓库地址。原样本 `xjd/jrm_bullion` 与核心名称的对应关系未确认。
3. 在 scope 中记录 domain、product_line、channel、entry_kind。授信先区分三套体系；账务先区分 biz/ledger；扩容 Kr 与主业务分开确认。能从代码确定的直接记录，确有多条不同业务路径时再澄清。
4. 不默认用户发起：入口可能是 RestEasy/BFF、外部渠道回调、运营后台、Quartz 任务或 JMQ 消费。`xjd_front` 不能仅凭名字当浏览器前端。
5. 按真实调用逐步扩展，不预读全部 21 库，更不扫描团队空间的 109 库。核心清单之外仍可能涉及息费、异步任务和其他仓库；共享缓存不标成金条独占。

## 对导航提示的验证

- 同步候选：front/gateway 到业务服务，业务服务到账户、授信、还款和账务。查调用点、接口与目标身份，再查已确认仓库的实现。
- 编排候选：lending 节点处理器和 gateway 回调处理链。查入口选择器、配置/注册声明、处理节点及实现；不能用文件排列或类名推断顺序。
- 异步候选：lending/repayment/account 事件到 processor/profit/message/market。核对 topic/tag/事件、发送条件、消费者注册和处理入口；不由 Wiki 直接补画消息连线。
- 数据归属：账户核心与门面、biz 与 ledger 等职责提示用于找读写代码。确认实体、访问点和实际拥有方；转发调用不当作本服务落库。

把导航选择与别名解析结果写入 flow.navigation；只保存 relevant_candidates、resolved_repositories、source 信息与尚未确认项，不把 wiki_hint 放进代码 evidence。

复杂链路先交付用户关注的主图，局部细节分别放在独立目录，每个目录具备自己的 flow.json、diagram.drawio 和完整依据，不在主图凭空增加 21 条泳道。

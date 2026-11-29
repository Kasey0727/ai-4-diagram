# XTeam 代码检索与实现理解

依据：用户提供的 2026-11-29 平台实测回复（CLI 0.1.44，特定账号和团队空间）。不是所有环境的通用保证；命令变化时读取当地帮助，不猜参数。

## 工具与返回粒度

统一使用 `-o json`。Shell 中给 URL、路径、符号和查询词正确加引号。定位和读取由 agent 调用 XTeam 工具完成，技能脚本不携带平台凭证或模拟检索。

```bash
xteam codebase list -n <关键词> -s 20 -o json
xteam codebase detail <id> -o json
xteam codebase branches <id> -s <branch> -o json
xteam codebase tree <id> -p <dir> -b <完整commit> -o json
xteam codebase file <id> <path> -b <完整commit> -o json
xteam codebase keyword <org/repo> <词> --ctx 3 --num 20 -o json
xteam codebase vector <完整gitUrl> <描述> --branch <branch> --limit 10 -o json
xteam codebase callgraph 'pkg.Class#method' --git-url <url> --branch <branch> --direction DOWN --depth 3 -o json
xteam codebase rpc-upstream <interface> <method> -o json
```

- `file/tree -b` 支持 commit。`file --repo org/repo` 可覆盖数字 ID，但仍需带 `-b` 固定读取版本。无版本参数的 `codebase read` 不用于证据读取。
- keyword 无 branch/commit 参数；vector 的 branch 及 callgraph 的位置只作线索，索引 commit 不透明。`vector --limit >=10`；callgraph 必须有 `--git-url` 且只限同仓。先浅层追踪，有业务需要再加深。
- `rpc-upstream` 查“谁调用此接口”，不能由消费者自动找到 provider 仓库。没有已确认的下游仓库时只画接口调用边界；用户提供下游仓库后可分别读取分析。
- XTeam 实测 `search code` 返回 403、`search csr` 无有效结果；初版不使用它们。
- 不将同名类推断为同一系统。跨系统依据优先用客户端声明、接口和服务配置；异步消息区分发布、通道、消费。
- 搜索时按业务入口、必要文件类型与上下文缩小范围；检索结果只用于找文件和符号，再读取目标 commit 的完整原文。

## v2 追踪策略

金条业务可先用 route_business.py 获取相关 Wiki 候选，再按 jintiao-navigation.md 消歧并核实完整仓库。搜索限于相关入口与调用，不因产品导航存在而读取全部候选。

- 编排型服务：查选择器、静态配置/Bean 注册、处理器实例和实现。动态顺序无运行证据时记录未知，不能把目录或类名顺序画成执行顺序。
- 同步跨仓：分别读取调用点、目标服务身份/客户端绑定、下游 provider 实现，记录契约和双方 repo/commit。不能靠同名方法连接系统。
- 异步：分别核对发送点、topic/tag/事件或常量定义、消费者注册和实现。已发送不等于已消费，订阅存在不等于某次处理成功。
- 定时任务：从任务注册/调度声明定位处理入口；不要补用户/前端泳道。读不到线上启用状态时保留配置未知。
- 数据：确认 DAO/Mapper/外部调用与实体归属，区分门面转发和持久化，特别核对 biz/ledger 双轨及共享缓存的实际用途。

## 版本与未知项

分支查询返回的 `commit.sha` 可以固定该分支当前版本，不能自动当成生产版本。生产查询可尝试以下只读路径，但要有应用成员权限，真实返回字段仍需补测：

```bash
cicd-cli app get <appName或代码库地址> --site pro -o json
cicd-cli group list <APP> --site pro -o json
cicd-cli group-version get <APP> <GROUPS> --site pro -o json
cicd-cli image get <APP> <IMAGE> --site pro -o json
```

按实际 group 记录目标环境和部署，不用某组版本概括整个应用。镜像短 SHA 仅作线索，必须在对应仓库唯一解析成完整 commit；分支当前头不代替部署时的 commit。无权限/映射不明时 `deployment.status=unverified`。

没有运行态配置查询能力。代码默认值不能当成生效开关；动态配置相关分支标“配置未核实”。只在用户提供可追溯配置证据后使用 `configuration.status=user_provided`。

空 content 为读取未确认；明确的 403、500、超时分别记录。空搜索结果不代表代码不存在。存入 `unknowns`，已证实的外部接口仍可画出，内部不补写。

Repo Wiki 的 `wiki-update-status` 仅反映 Wiki 的 branchCommit/createTime，不能填成代码搜索索引版本。单个搜索结果匹配也不证明全索引同步。

## 仓库范围与授权

从入口仓库开始，按明确关联逐步扩大；不硬性读取 3–8 个仓库。记录 repo、登记状态、读取 commit、Wiki 版本旁证和未展开原因。`codebase list/detail` 可核实登记信息；后端可读不要求沙箱 git 可读。

登记/同步是额外写操作：未经用户对该操作授权，不调用 `codebase xingyun sync` 或 `codebase create`。读取失败时先降级说明，不自行扩权或登记。

## 仍待平台确认

部署返回字段、group/灰度对应关系；代码搜索索引版本和配额；版本化代码链接；图片读取能力；artifacts 更新是否为快照。保留当前可证实范围，不阻塞无关代码分析。

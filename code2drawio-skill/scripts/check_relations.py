"""Schema-v2 structural checks for scenarios, service contracts, messages and orchestration."""


def inspect_relations(flow, groups):
    errors = []
    repos, participants, steps, edges, evidence, unknowns = (groups[k] for k in
        ('repositories', 'participants', 'steps', 'edges', 'evidence', 'unknowns'))
    def require(ok, message):
        if not ok:
            errors.append(message)
    def unknown(value):
        return isinstance(value, str) and value in unknowns
    def refs(value, label, repo_ids=None, required=True):
        valid = isinstance(value, list) and all(isinstance(v, str) and v in evidence for v in value)
        require(valid and (bool(value) or not required), f'{label}: 缺少有效代码依据')
        if valid and repo_ids is not None:
            require(all(evidence[v].get('repo_id') in repo_ids for v in value), f'{label}: 依据不属于对应泳道仓库')
    def object_field(parent, key, label):
        value = parent.get(key, {})
        require(isinstance(value, dict), f'{label}: {key} 须为对象')
        return value if isinstance(value, dict) else {}

    scope = flow.get('scope', {})
    for key in ('domain', 'product_line', 'channel'):
        require(isinstance(scope.get(key), str) and bool(scope[key].strip()), f'scope 缺少 {key}（未确认时明确填写）')
    require(scope.get('entry_kind') in ('request', 'callback', 'message', 'scheduled', 'manual', 'unknown'), 'scope.entry_kind 无效')
    require(scope.get('scenario_status') in ('resolved', 'unverified'), 'scope.scenario_status 须为 resolved/unverified')
    if scope.get('scenario_status') == 'unverified' or scope.get('entry_kind') == 'unknown':
        require(unknown(scope.get('unknown_id')), '未确认业务场景需 scope.unknown_id')
    if scope.get('entry_kind') in ('message', 'scheduled'):
        trigger = object_field(scope, 'trigger', 'scope')
        require(bool(trigger.get('description')), '消息/定时入口需 trigger.description')
        if not unknown(trigger.get('unknown_id')):
            refs(trigger.get('evidence_ids'), '入口注册/触发依据')

    for pid, participant in participants.items():
        require(participant.get('kind') in ('service', 'module', 'external', 'datastore', 'queue'), f'{pid}: 缺少有效 kind')
        owned = participant.get('repo_ids')
        require(isinstance(owned, list) and all(isinstance(r, str) and r in repos for r in owned), f'{pid}: repo_ids 无效')
        if participant.get('kind') in ('service', 'module'):
            require(bool(owned), f'{pid}: 服务/模块需绑定已读取仓库；未知外部方用 external')
        identity = object_field(participant, 'identity', pid)
        if not unknown(identity.get('unknown_id')):
            refs(identity.get('evidence_ids'), f'{pid} 身份依据')

    for eid, edge in edges.items():
        start, end = steps.get(edge.get('source')), steps.get(edge.get('target'))
        if start is None or end is None:
            continue
        source, target = participants.get(start.get('participant')), participants.get(end.get('participant'))
        if source is None or target is None:
            continue
        cross = start.get('participant') != end.get('participant')
        if edge.get('kind') == 'flow' and cross:
            shared_repos = set(source.get('repo_ids', [])) & set(target.get('repo_ids', []))
            require(bool(shared_repos) and 'module' in (source.get('kind'), target.get('kind')),
                    f'{eid}: 跨系统连线应显式使用 sync/async/return，而非内部 flow')
        if edge.get('kind') == 'sync' and cross:
            call = object_field(edge, 'call', eid)
            if call.get('unknown_id') is not None:
                require(unknown(call['unknown_id']), f'{eid}: call.unknown_id 不存在')
            require(bool(call.get('protocol')) and bool(call.get('contract')), f'{eid}: 缺少协议或调用契约标识')
            require(call.get('resolution') in ('expanded', 'boundary'), f'{eid}: call.resolution 无效')
            refs(call.get('caller_evidence_ids'), f'{eid} 调用点', source.get('repo_ids', []))
            if call.get('resolution') == 'expanded':
                require(end.get('type') != 'external', f'{eid}: 已展开调用不能把目标步骤仍标为 external')
                refs(call.get('target_identity_evidence_ids'), f'{eid} 目标身份')
                refs(call.get('provider_evidence_ids'), f'{eid} 下游实现', target.get('repo_ids', []))
            else:
                require(unknown(call.get('unknown_id')), f'{eid}: 未展开调用需 call.unknown_id')
                if call.get('target_identity_evidence_ids'):
                    refs(call['target_identity_evidence_ids'], f'{eid} 目标身份')
        if edge.get('kind') == 'return' and cross:
            request = edges.get(edge.get('request_edge'))
            require(request is not None and request.get('kind') == 'sync', f'{eid}: 返回需关联同步 request_edge，不能把异步完成当同步返回')
            if request is not None:
                req_start, req_end = steps.get(request.get('source'), {}), steps.get(request.get('target'), {})
                require(req_start.get('participant') == end.get('participant')
                        and req_end.get('participant') == start.get('participant'), f'{eid}: 返回双方与请求不匹配')
        if edge.get('kind') == 'async':
            message = object_field(edge, 'message', eid)
            stage = message.get('stage')
            require(stage in ('publish', 'deliver', 'consume'), f'{eid}: 消息需标明 publish/deliver/consume')
            require(bool(message.get('transport')), f'{eid}: 缺少消息通道类型')
            unresolved = unknown(message.get('unknown_id'))
            if message.get('unknown_id') is not None:
                require(unresolved, f'{eid}: message.unknown_id 不存在')
            require(bool(message.get('topic') or message.get('event')) or unresolved, f'{eid}: 缺少 topic/event 或明确的未知项')
            if stage in ('publish', 'deliver'):
                refs(message.get('producer_evidence_ids'), f'{eid} 发送点', source.get('repo_ids', []))
            if stage in ('consume', 'deliver'):
                if not unresolved:
                    refs(message.get('consumer_evidence_ids'), f'{eid} 消费实现', target.get('repo_ids', []))
                    refs(message.get('subscription_evidence_ids'), f'{eid} 消费订阅', target.get('repo_ids', []))
                else:
                    for key in ('consumer_evidence_ids', 'subscription_evidence_ids'):
                        if message.get(key):
                            refs(message[key], f'{eid} {key}', target.get('repo_ids', []))
            if stage == 'publish':
                require(target.get('kind') == 'queue', f'{eid}: publish 目标应为消息通道泳道；直连消费方用 deliver')
            if stage == 'consume':
                require(source.get('kind') == 'queue', f'{eid}: consume 来源应为消息通道泳道')
            if stage == 'deliver' and not unresolved:
                require(bool(message.get('producer_topic')) and message.get('producer_topic') == message.get('consumer_topic'),
                        f'{eid}: 已确认消息链需有一致的 producer_topic/consumer_topic')
                require(message.get('routing_status') == 'matched', f'{eid}: topic/tag/事件路由未核实则需 message.unknown_id')
            for field in ('retry', 'idempotency', 'failure_handling'):
                if message.get(field):
                    refs(message[field].get('evidence_ids'), f'{eid} {field} 的代码依据')

    orchestrations = flow.get('orchestrations')
    require(isinstance(orchestrations, list), 'v2 需要 orchestrations 数组（无则 []）')
    orchestration_ids = set()
    for item in orchestrations if isinstance(orchestrations, list) else []:
        oid = item.get('id')
        require(isinstance(oid, str) and bool(oid) and oid not in orchestration_ids, '编排 id 无效或重复')
        orchestration_ids.add(oid)
        require(item.get('entry_step') in steps, f'{oid}: 编排入口步骤不存在')
        require(item.get('order_status') in ('static', 'unverified'), f'{oid}: order_status 无效')
        refs(item.get('selection_evidence_ids'), f'{oid} 编排选择器')
        refs(item.get('node_evidence_ids'), f'{oid} 节点实现')
        ordered = item.get('ordered_step_ids')
        require(isinstance(ordered, list) and all(isinstance(s, str) and s in steps for s in ordered), f'{oid}: 编排步骤引用无效')
        if item.get('order_status') == 'static':
            refs(item.get('definition_evidence_ids'), f'{oid} 静态编排定义')
            require(bool(ordered), f'{oid}: 静态编排需记录有依据的步骤顺序')
            if isinstance(ordered, list):
                for a, b in zip(ordered, ordered[1:]):
                    require(any(e.get('source') == a and e.get('target') == b for e in edges.values()),
                            f'{oid}: 编排顺序与图中连线不一致：{a} → {b}')
        else:
            require(unknown(item.get('unknown_id')), f'{oid}: 未核实编排需 unknown_id')
            require(ordered == [], f'{oid}: 顺序未核实时不可填确定的 ordered_step_ids')
    for sid, step in steps.items():
        if step.get('orchestration_id') is not None:
            require(step['orchestration_id'] in orchestration_ids, f'{sid}: orchestration_id 不存在')

    accesses = flow.get('data_access')
    require(isinstance(accesses, list), 'v2 需要 data_access 数组（无则 []）')
    for access in accesses if isinstance(accesses, list) else []:
        label = access.get('id', 'data_access')
        step = steps.get(access.get('step'))
        require(step is not None and bool(access.get('entity')), f'{label}: 缺少步骤或实体')
        require(access.get('operation') in ('read', 'write', 'delete', 'forward'), f'{label}: operation 无效')
        actor = participants.get(step.get('participant')) if step else None
        refs(access.get('access_evidence_ids'), f'{label} 访问点', actor.get('repo_ids', []) if actor else [])
        require(access.get('owner_status') in ('confirmed', 'unverified'), f'{label}: owner_status 无效')
        owner = participants.get(access.get('owner_participant'))
        if access.get('owner_status') == 'confirmed':
            require(owner is not None, f'{label}: 数据拥有方泳道不存在')
            refs(access.get('owner_evidence_ids'), f'{label} 数据归属', owner.get('repo_ids', []) if owner else [])
            if step and access.get('operation') in ('write', 'delete'):
                require(step.get('participant') == access.get('owner_participant'), f'{label}: 实际写入应放在拥有方泳道；门面调用标 forward')
        else:
            require(unknown(access.get('unknown_id')), f'{label}: 未确认数据归属需 unknown_id')
    for item in flow.get('related_diagrams', []):
        require(isinstance(item, dict) and bool(item.get('label')) and bool(item.get('folder')),
                'related_diagrams 条目须有 label 与实际会话相对 folder')
    return errors

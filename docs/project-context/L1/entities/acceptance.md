# 实体：Acceptance

## 它是什么

Acceptance 不是单个按钮或单个接口，而是这个项目里承接“阶段产物是否达标、是否允许继续推进”的长期稳定对象。

它连接了四层东西：

1. `workflow.py` 中定义的 stage gate / artifact rule / quality threshold
2. `acceptance_services.py` 中的验收项生成、状态流转与排序
3. `product_processors.py` 中推进动作对 acceptance 状态的读取
4. `ChannelDiscussion.tsx` 中对验收状态与推荐动作的前端展示

因此，Acceptance 在这个项目里不是附属信息，而是“把讨论结果收束为可推进状态”的关键桥梁。

## 长期稳定属性

### 状态模型

当前主要状态集合为：

- `pending`
- `discussing`
- `review_pending`
- `completed`
- `archived`

核心定义位置：

- [acceptance_services.py](../../../agentworld_app/src/agentworld_app/domain/acceptance_services.py)

### 来源类型

Acceptance item 至少包含两类来源：

- 系统项：由 workflow gate 与 stage requirement 推导生成
- 讨论/用户驱动项：围绕阶段缺口继续展开

当前最关键的是系统项，因为它直接把 workflow 的规则落成“用户可见、可讨论、可复核”的对象。

### 与 Review Policy 的关系

Acceptance 是否需要逐项通过，还是按房间整体复核，与 review policy 有直接关系。

相关位置：

- [review_policy.py](../../../agentworld_app/src/agentworld_app/domain/review_policy.py)
- [product_processors.py](../../../agentworld_app/src/agentworld_app/runtime/product_processors.py)

也就是说，Acceptance 不是孤立状态机，它受 review granularity 控制。

## 它在项目中的作用

Acceptance 的作用不是“列一个 checklist”，而是：

- 把抽象 gate 规则变成结构化待办与验收对象
- 把 discussion 与 review 结果沉淀成可推进状态
- 给前端一个可以稳定展示当前缺口和下一步动作的对象
- 给推进动作一个可以明确阻断或放行的依据

## 它会从什么状态走到什么状态

长期来看，Acceptance 的理想演化路径是：

1. 系统根据 stage requirement 和 gate 计算生成缺口
2. 这些缺口变成可讨论的 acceptance item
3. 讨论后进入 `review_pending`
4. review 通过后进入 `completed`
5. 不再相关的项进入 `archived`
6. 当所有关键 acceptance 条件满足后，阶段推进动作可被放行

## 当前最需要盯住的变化点

这个实体当前最敏感的不是字段增删，而是一致性：

- review 通过后是否稳定落到 `completed`
- completed 是否真实影响 stage gate 与推进动作
- 前端是否把 completed / review_pending 的差异正确展示出来
- 刷新、回滚、重新讨论时状态是否还能保持一致

## 何时需要继续更新这个实体文档

当以下任一情况出现时，应更新本实体文档，而不是只写进单次 L3：

- acceptance 状态集合变化
- review granularity 发生结构性变化
- gate 与 acceptance 的关联方式变化
- rollback 与 acceptance 的耦合显著增强

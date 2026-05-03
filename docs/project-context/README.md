# AgentWorld 项目上下文（L1/L2/L3）

## 1. 这套上下文服务什么问题

这个仓库不是单一应用，而是一个仍在快速共演化的 monorepo：

- `agentflow/` 提供 packet-first agent runtime / processor / workspace / plugin 能力
- `agentworld_app/` 承担小说创作产品后端、工作流、验收、内容网络与运行时装配
- `react/` 承担工作台前端与交互承接

因此，这个项目的上下文管理重点不是“记录所有历史”，而是持续回答三件事：

1. 这个仓库当前整体在推进什么产品目标
2. 当前阶段真正要打通的是哪一条能力链路
3. 下一个人接手时，应该从哪个最小推进单元继续，而不是重新通读全仓

---

## 2. 结合当前仓库后的判断：哪些信息值得沉淀

### 2.1 适合沉淀到 L1 的全局信息

L1 只放跨阶段都稳定成立、并且会反复影响判断的内容。

当前仓库最值得放入 L1 的内容：

- **全局目标**：把多 agent 小说创作工作台做成“可持续运行、可追踪、可复核、可回滚”的系统，而不是一次性生成器。
- **仓库边界**：这是单仓 monorepo，但存在两层产品边界：SDK（`agentflow/`）与 Novel App（`agentworld_app/` + `react/`）。参考 [repository-boundaries.md](repository-boundaries.md)。
- **产品主流程地图**：默认房间/阶段为 `stage1_world -> stage2_outline -> stage3_director`，分别对应 `outline -> chapter_plan -> director_notes`，参考 [workflow.py](../agentworld_app/src/agentworld_app/domain/workflow.py)。
- **核心推进原则**：优先修共享层与状态机一致性，前端只做必要承接；不能只看单测，要结合真实页面验证，参考 [project-understanding.md](project-understanding.md)。
- **长期稳定实体候选**：
  - 仓库层实体：SDK 层、App 后端层、React 工作台层
  - 业务层实体：Workflow、Acceptance Checklist、Review Policy、Rollback、Content Network、Room/Stage

这些内容决定“项目整体是什么、边界在哪、不能偏离哪些约束”。

### 2.2 适合沉淀到 L2 的阶段信息

L2 放“某个阶段要达到什么状态”。

基于当前代码与 git 变更，现阶段最合适的 L2 不是泛泛的“继续做小说应用”，而是：

- **阶段主题：验收 / 复核 / 推进门禁一致化**

原因：

- 当前改动集中在 [acceptance_services.py](../agentworld_app/src/agentworld_app/domain/acceptance_services.py) 与 [ChannelDiscussion.tsx](../react/src/components/ChannelDiscussion.tsx)
- `workflow.py` 已经定义了 stage gate、chapter gate、artifact requirements、quality threshold
- 项目理解文档也明确强调“不能只靠测试，要真实打开页面验证回复、重试、工具调用、刷新状态一致性”

因此当前阶段的 L2 应该围绕：

- 验收项状态流转是否闭环：`pending / discussing / review_pending / completed / archived`
- 复核通过后，后端状态、前端显示、推荐动作是否一致
- 阶段门禁（stage gate）与章节门禁（chapter gate）是否真实驱动后续动作，而不是仅做展示
- 浏览器侧是否能真实观察到一致的状态结果

### 2.3 适合沉淀到 L3 的单次推进信息

L3 放“一次最小但有意义的推进单元”，强调停点、变化、证据、真实交付落点。

当前最适合的 L3 单元不是按目录切，而是按闭环切：

1. **验收结果状态机变更**
   - 后端如何把复核结果映射为 `completed` 或留在待处理状态
   - 真实改动落点：`acceptance_services.py`

2. **前端验收展示与动作映射**
   - `review_pending + passed` 时展示什么状态、按钮、提示
   - 真实改动落点：`ChannelDiscussion.tsx`

3. **阶段推进联调与验证证据**
   - 页面上是否能看到 assistant 回复
   - review 后是否正确推进
   - 页面刷新后状态是否一致
   - 这类证据不应只写在 commit message，应在 L3 记录“本轮验证到了哪里、缺什么截图/浏览器证据”

---

## 3. 建议采用的 L1 / L2 / L3 目录结构

建议把上下文单独放在 `docs/project-context/`，避免和产品文档、API 文档混写。

```text
docs/
  project-context/
    README.md                    # 使用说明与读取顺序
    L1/
      overview.md                # 全局目标、边界、阶段地图、核心实体索引
      entities/
        architecture.md          # SDK / App / React 三层边界与职责
        workflow.md              # Room/Stage/Artifact/Gate 主流程实体
        acceptance.md            # 验收、复核、推进门禁的长期定义
        content-network.md       # 内容网络与资料沉淀对象
    L2/
      acceptance-gate-alignment/
        overview.md              # 当前阶段目标态、范围、完成判定
        entities/
          review-policy.md       # 本阶段重点实体：复核策略与粒度
          rollback-scope.md      # 与推进门禁相关的回滚边界
        L3/
          2026-04-18-acceptance-status-loop.md
          2026-04-18-ui-review-pending-mapping.md
          2026-04-18-browser-validation-gap.md
    state/
      workflow-state.md          # 当前有效阶段/门禁/关键状态
      acceptance-state.md        # 当前有效验收闭环状态与已知缺口
      ui-validation-state.md     # 浏览器验证到哪、缺哪些证据
    knowledge/
      rules.md                   # 默认必须遵守的规则
      experience.md              # 非强制但可复用经验
```

---

## 4. 为什么这个结构适合当前项目

### 4.1 L1 不应只写成“项目介绍”

当前仓库已经有：

- [README.md](../README.md)
- [agentworld_app/README.md](../agentworld_app/README.md)
- [NOVEL_APP_PLAN.md](NOVEL_APP_PLAN.md)
- [repository-boundaries.md](repository-boundaries.md)
- [project-understanding.md](project-understanding.md)

但这些文档解决的问题不同：

- README 更偏对外说明
- Plan 更偏产品初始设想
- repository-boundaries 更偏边界决策
- project-understanding 更偏当前要求与经验

缺的是一层“把这些东西收束成当前仍有效的上下文入口”。

所以 L1 的作用不是复制它们，而是给出：

- 现在这仓库整体目标是什么
- 当前阶段地图怎么读
- 哪些实体值得长期追踪
- 接下来应该优先看哪个 L2

### 4.2 L2 应按“阶段目标态”而不是按技术目录建

如果按 `backend/frontend/runtime` 建 L2，会回到“按代码分区管理”，但项目实际推进是按能力链路推进的。

当前最强的推进线索是“验收-复核-门禁一致化”，所以应该把这一整条链当作一个 L2。这样才能把：

- `acceptance_services.py`
- `workflow.py`
- `product_processors.py`
- `ChannelDiscussion.tsx`
- 浏览器验证要求

放在同一个阶段语境下管理，而不是分散在后端/前端两边各写一份。

### 4.3 state/ 要只保留当前有效状态，不复写历史

这个项目会频繁试错。如果把每轮细节都堆进状态表，下一次读取成本会越来越高。

因此：

- L3 负责记录“这一次做了什么、为什么停在这里”
- `state/` 只记录“现在有效状态是什么”

例如：

- `workflow-state.md`：当前主要门禁由哪些 artifact / review 决定
- `acceptance-state.md`：当前 acceptance checklist 的主状态模型、已知未闭环点
- `ui-validation-state.md`：真实浏览器验证到哪里、还欠什么验证

---

## 5. 如果要落盘，最值得先记录哪些内容

建议第一批只落最小必要集，不要一次建很多空文档。

### 第一批必建

1. `docs/project-context/README.md`
   - 写读取顺序：先 L1，再当前 L2，再最近 L3，再 state

2. `docs/project-context/L1/overview.md`
   - 记录全局目标、仓库边界、阶段地图、当前主阶段入口

3. `docs/project-context/L2/acceptance-gate-alignment/overview.md`
   - 记录当前阶段的目标态、完成标准、涉及文件、当前停点

4. `docs/project-context/state/workflow-state.md`
   - 记录当前有效 workflow / gate 状态解释

5. `docs/project-context/state/acceptance-state.md`
   - 记录 acceptance checklist 当前有效状态机与已知缺口

6. 一个当前 L3 文件
   - 例如 `2026-04-18-acceptance-status-loop.md`
   - 记录这轮修改触及了什么、还缺什么验证

### 第二批再补

只有当这些主题持续跨多个 L3 出现时，再补：

- `L1/entities/acceptance.md`
- `L1/entities/workflow.md`
- `L1/entities/content-network.md`
- `knowledge/rules.md`
- `knowledge/experience.md`

也就是说，现在不要为了“结构完整”把所有文档一次性写满。

---

## 6. 第一批文档各自应该写什么

### `L1/overview.md`

只写：

- 项目整体目标
- monorepo 边界
- 当前稳定主流程（stage1/2/3）
- 当前主要推进阶段是哪一个 L2
- 必读索引

### `L2/acceptance-gate-alignment/overview.md`

只写：

- 这个阶段要解决什么问题
- 为什么现在是它而不是别的
- 涉及哪些真实文件
- 完成标准是什么
- 现在卡在哪
- 下一个 L3 应怎么拆

### `state/workflow-state.md`

只写当前有效结论，例如：

- 当前房间主阶段映射与 artifact requirement
- stage gate / chapter gate 的主要判定口径
- 当前是否已进入“以 review quality 作为关键门禁”的阶段

### `state/acceptance-state.md`

只写当前有效结论，例如：

- acceptance item 目前状态集合
- review 通过后状态如何落到 completed
- 前端有哪些状态分支已经承接，哪些仍待验证

### `L3/*.md`

每个 L3 只写：

- 本次目标
- 开始前状态
- 本次改动
- 实际交付落点（代码文件）
- 验证证据
- 单元结束状态
- 下一步建议

---

## 7. 结合当前仓库，建议的首个 L3 主题

建议先建这一个：

### `2026-04-18-acceptance-status-loop.md`

因为它直接承接当前变更：

- [acceptance_services.py](../agentworld_app/src/agentworld_app/domain/acceptance_services.py)
- [ChannelDiscussion.tsx](../react/src/components/ChannelDiscussion.tsx)

它应记录：

- 复核结果通过后，后端把哪些验收项状态置为 `completed`
- 前端对 `review_pending + passed` 的展示与动作建议如何映射
- 还没有完成的验证：真实浏览器里 review、刷新、继续推进是否一致

这个 L3 会比“记录今天改了两个文件”更有价值，因为它保留的是“本轮闭环推进到了哪”。

---

## 8. 建议的读取顺序

下次接手时，建议按这个顺序读：

1. `docs/project-context/L1/overview.md`
2. 当前活跃 `L2/acceptance-gate-alignment/overview.md`
3. 最近一个相关 `L3/*.md`
4. `state/workflow-state.md`
5. `state/acceptance-state.md`
6. 再按需回到真实代码文件

这样能最快恢复：

- 项目整体在做什么
- 当前阶段在攻什么
- 最新停点在哪里
- 下一步从哪接

---

## 9. 当前结论

对这个仓库，最适合的不是“大而全项目百科”，而是：

- 用 **L1** 锁定全局目标、阶段地图与仓库边界
- 用 **一个当前活跃的 L2** 聚焦“验收 / 复核 / 推进门禁一致化”
- 用 **少量 L3** 记录本轮真实闭环推进
- 用 **state/** 保存当前有效状态，而不是保存所有历史

如果你要真的开始维护，建议先从上述“第一批必建”那 6 个文件开始。
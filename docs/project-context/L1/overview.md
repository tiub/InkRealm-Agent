# L1 总览

## 全局目标

这个仓库当前的核心目标，不是单点生成能力，而是把多 agent 小说创作工作台做成一个：

- 可持续运行
- 可追踪信息流
- 可复核阶段产物
- 可通过门禁推进
- 可在前端真实观察状态变化

对应仓库中的两层产品：

- `agentflow/`：packet-first agent runtime / processor / workspace / plugin
- `agentworld_app/` + `react/`：小说创作产品层

## 仓库边界

当前仓库是单仓 monorepo，但边界清晰：

- SDK 层：`agentflow/`
- App 层：`agentworld_app/`
- UI 层：`react/`

参考：

- [README.md](../../README.md)
- [repository-boundaries.md](../../repository-boundaries.md)
- [agentworld_app/README.md](../../agentworld_app/README.md)

## 稳定主流程地图

当前产品主流程以房间 / 阶段推进：

- `stage1_world` → 对应 `outline`
- `stage2_outline` → 对应 `chapter_plan`
- `stage3_director` → 对应 `director_notes`

这些映射与门禁规则定义在：

- [workflow.py](../../../agentworld_app/src/agentworld_app/domain/workflow.py)

## 当前活跃阶段

当前最活跃、最值得持续跟踪的阶段不是“泛化的小说生成”，而是：

- **验收 / 复核 / 推进门禁一致化**

原因：

- 当前改动集中在验收状态闭环与前端承接
- `workflow.py` 已把 gate、artifact rule、quality threshold 明确定义
- 当前要求明确强调真实浏览器验证，而不只是测试通过

当前应优先进入：

- [L2/acceptance-gate-alignment/overview.md](../L2/acceptance-gate-alignment/overview.md)

## 长期追踪实体索引

第一批值得长期追踪的稳定实体：

- 架构边界：SDK / App / UI
- Workflow：房间、阶段、artifact、gate
- Acceptance：验收项、复核结果、推进闭环
- Content Network：实体资料、状态资料、产出资料、共识资料

目前先不把所有实体单独展开；只有跨多个 L3 持续出现时，再拆到 `entities/`。

## 必读顺序

1. 本文件
2. [L2/acceptance-gate-alignment/overview.md](../L2/acceptance-gate-alignment/overview.md)
3. 最近一个相关 L3
4. [state/workflow-state.md](../state/workflow-state.md)
5. [state/acceptance-state.md](../state/acceptance-state.md)

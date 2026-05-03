# L2：验收 / 复核 / 推进门禁一致化

## 阶段目标

这一阶段的目标不是单独修某个页面或某个接口，而是打通一条一致化链路：

- 验收项如何生成与维护
- 复核结果如何影响验收项状态
- 阶段门禁如何读取这些结果
- 前端如何正确展示当前状态与下一步动作
- 浏览器中是否能真实观察到一致结果

## 为什么当前阶段是它

当前代码与变更线索表明，仓库最近推进点集中在：

- [acceptance_services.py](../../../agentworld_app/src/agentworld_app/domain/acceptance_services.py)
- [product_processors.py](../../../agentworld_app/src/agentworld_app/runtime/product_processors.py)
- [ChannelDiscussion.tsx](../../../react/src/components/ChannelDiscussion.tsx)

其中最强信号来自：

- 验收项状态模型：`pending / discussing / review_pending / completed / archived`
- `workflow.py` 中的 stage gate / chapter gate / quality threshold
- 前端对 review pending、推荐动作、门禁动作的承接

这说明当前阶段本质上是在收敛“验收闭环是否真能驱动阶段推进”。

## 阶段完成标准

满足以下条件时，可认为这一 L2 基本完成：

1. 复核通过后，后端状态落点明确且一致
2. 前端对不同验收状态的展示与动作推荐一致
3. stage gate / chapter gate 不只是展示字段，而是真正影响推进动作
4. 浏览器中能验证以下现象：
   - assistant 回复真实出现
   - review 后状态正确变化
   - 页面刷新后状态不回退
   - 继续推进时不会出现旧状态残留
5. 对当前闭环的证据能在最近的 L3 中找到，而不是只能靠口头说明

## 当前涉及的关键文件

- [workflow.py](../../../agentworld_app/src/agentworld_app/domain/workflow.py)
- [acceptance_services.py](../../../agentworld_app/src/agentworld_app/domain/acceptance_services.py)
- [product_processors.py](../../../agentworld_app/src/agentworld_app/runtime/product_processors.py)
- [ChannelDiscussion.tsx](../../../react/src/components/ChannelDiscussion.tsx)
- [project-understanding.md](../../project-understanding.md)

## 当前停点判断

从现有改动看，后端与前端已经开始围绕“review 通过后应视为完成”做闭环，但还不能仅凭代码判断这一阶段结束。

当前停点更像是：

- **状态机与 UI 映射已推进**
- **真实浏览器验证证据仍可能不足**

因此当前阶段不应直接关闭，而应继续拆成若干 L3，分别记录：

- 状态机变更
- UI 映射承接
- 浏览器验证缺口

## 当前建议的 L3 切法

- `2026-04-18-acceptance-status-loop.md`
  - 关注复核结果到 completed 的状态闭环
- `2026-04-18-ui-review-pending-mapping.md`
  - 关注前端展示与推荐动作映射
- `2026-04-18-browser-validation-gap.md`
  - 关注真实页面验证与证据缺口

其中优先维护第一个 L3，后两个只有在后续工作继续展开时再建。

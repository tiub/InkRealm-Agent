# 当前有效 Acceptance 状态

## 当前状态集合

当前 acceptance item 的主要状态集合为：

- `pending`
- `discussing`
- `review_pending`
- `completed`
- `archived`

定义位置：

- [acceptance_services.py](../../../agentworld_app/src/agentworld_app/domain/acceptance_services.py)

## 当前有效状态排序理解

当前排序优先级为：

- `discussing`
- `review_pending`
- `pending`
- `completed`
- `archived`

这说明当前交互优先突出“正在讨论 / 待复核”的验收项，而不是简单按创建顺序展示。

## 当前有效闭环理解

从现有代码看，验收服务已经把“复核通过”视为进入 `completed` 的关键条件之一。

因此当前 acceptance 闭环应理解为：

1. 系统根据 stage requirement 生成或同步系统验收项
2. 用户或 agent 围绕验收项讨论，状态进入 `discussing`
3. 进入复核后状态为 `review_pending`
4. 若复核通过，则应进入 `completed`
5. 不再需要的系统项可进入 `archived`

## 当前已知重点

当前最应持续关注的不是状态名称本身，而是以下一致性：

- 后端是否真的把 review 通过落成 `completed`
- 前端是否正确承接 `review_pending` 与 `completed` 的区别
- 推荐动作是否基于真实状态，而不是基于过时快照
- 页面刷新后状态是否能保持一致

## 当前仍待补强的部分

仅凭当前代码还不能证明以下事项已经完全闭环：

- 浏览器中 review 后状态是否立即反映
- 刷新后的 snapshot 是否与后端一致
- gate 推荐动作是否完全以最新 acceptance 状态为依据

这些验证结论应继续写入最近 L3，而不是堆积在本状态表中。

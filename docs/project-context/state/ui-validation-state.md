# 当前有效 UI 验证状态

## 这份状态表记录什么

这份文件只记录“当前前端 / 浏览器验证推进到了哪里”，不记录完整历史，也不替代具体 L3。

如果某轮验证包含操作路径、截图、详细现象，应写入新的 L3；这里只保留下一次继续推进时必须先知道的有效状态。

## 当前验证口径

当前 UI 验证必须覆盖真实页面，而不是只依赖：

- 单元测试
- 接口测试
- 代码阅读

当前口径来源：

- [project-understanding.md](../../project-understanding.md)
- [2026-04-18-browser-validation-gap.md](../L2/acceptance-gate-alignment/L3/2026-04-18-browser-validation-gap.md)

## 当前已确认的部分

当前已确认的是代码层承接方向，而不是完整页面闭环：

- Acceptance 状态模型已明确存在 `review_pending` 与 `completed`
- Workflow 推荐动作与 gate 判断已进入前后端联动范围
- 前端已开始承接 review pending / passed 场景

这些结论主要来自：

- [acceptance_services.py](../../../agentworld_app/src/agentworld_app/domain/acceptance_services.py)
- [workflow.py](../../../agentworld_app/src/agentworld_app/domain/workflow.py)
- [product_processors.py](../../../agentworld_app/src/agentworld_app/runtime/product_processors.py)
- [ChannelDiscussion.tsx](../../../react/src/components/ChannelDiscussion.tsx)

## 当前仍未确认的部分

截至目前，以下事项仍应视为“未完成页面验证”：

1. 发送消息后 assistant 回复是否稳定出现
2. review 后 acceptance 状态是否立即切换并正确显示
3. 推荐动作是否会随 review / completed 状态实时变化
4. 页面刷新后 snapshot 是否与后端保持一致
5. gate 满足与不满足时，推进动作是否分别正确放行 / 阻断
6. 重新生成、工具调用、agent 协作等关键路径是否在页面中真实可见

## 当前有效判断

当前项目在 UI 验证层面的状态应判断为：

- **代码承接已推进**
- **浏览器闭环证据仍不足**

因此任何“这一阶段已完成”的判断，都还应要求看到浏览器证据，而不能只根据代码 diff 下结论。

## 下一次继续时优先验证顺序

建议按以下顺序补证据：

1. assistant 回复可见性
2. review 后状态变化
3. 页面刷新后一致性
4. 继续推进动作是否正确
5. 重新生成 / 工具调用 / agent 协作是否真实发生

## 更新规则

只有在以下情况发生时，才更新本状态表：

- 某类页面验证已经明确通过
- 某类页面验证被证明失败或有新阻塞
- 当前优先验证顺序发生变化

截图、操作日志、页面现象等细节不要堆在这里，继续写入新的 L3。

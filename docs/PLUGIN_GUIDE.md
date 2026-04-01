# AgentFlow 插件补充说明

这份文档补充当前 SDK 中比较重要的两个插件能力，方便后续开发时快速回忆。

## 1. ReasoningFilterPlugin

用途：

- 过滤模型输出里的思维链片段
- 避免 `<think>...</think>`、`[reasoning]...[/reasoning]` 这类内容进入长期历史
- 保留最终可见答案，供后续消息构建继续使用

为什么需要它：

- 思维链对调试可能有用
- 但对长期历史并不稳定，也容易污染后续上下文
- 在产品里，历史更应该保存“结果”和“结构化动作”，而不是推理噪音

适用场景：

- 长对话
- 多 agent 协作
- 需要长期保留房间历史的产品

## 2. ContextRolloverPlugin

用途：

- 当当前 chain 的上下文接近阈值时
- 自动总结当前 chain
- 创建 successor chain
- 让 agent 在新的 chain 上继续工作

这个能力的设计重点不是“复制 agent”，而是“切换 chain”。

也就是说：

- agent 身份不变
- 当前活跃历史视图变了
- 所以表现得像“新的 agent”，但底层仍是同一个 agent

## 3. Context rollover 的链路模型

假设：

- `chain1` 到达阈值
- 插件触发 rollover
- 创建 `chain2`

则：

- `chain2` 里会有一条 handoff summary
- summary 记录 `rollover_from_chain=chain1`
- 后续默认只加载 `chain2`

## 4. 查询旧链

系统支持 `query_history` 的 `chain-switch` 模式。

它的语义不是：

- 把旧链全文塞回当前上下文

而是：

- 临时在旧 chain 上运行一次查询
- 用旧 chain 的完整上下文回答
- 再把结果作为 response 回到当前 chain

这更适合长链产品，因为：

- 不会污染新链上下文
- 不会让每次查询都把旧历史重新灌回来
- 更符合 `InfoPacket / chain` 的设计理念

## 5. 推荐组合

如果你在做长会话、多 agent 或长期项目型产品，建议：

- `MemoryPlugin`
  负责当前 chain 历史加载
- `ReasoningFilterPlugin`
  负责过滤无价值推理噪音
- `ContextRolloverPlugin`
  负责链代际切换
- `query_history`
  负责回查旧链

## 6. 对产品层的意义

这几个插件和 processor 组合起来以后，比较适合支撑：

- IDE assistant
- 长项目协作 agent
- 多房间创作产品
- 长篇小说写作
- 长期知识工作流

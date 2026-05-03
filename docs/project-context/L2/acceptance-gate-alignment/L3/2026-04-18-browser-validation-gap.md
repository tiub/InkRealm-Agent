# L3：2026-04-18 浏览器验证缺口

## 本次目标

把“当前阶段还缺哪些真实页面验证证据”单独落成一个 L3，避免这些要求散落在代码、口头说明或 commit 描述里。

## 为什么这个 L3 现在值得单独存在

当前项目对完成标准有一个明确要求：

- 不能只靠单测或接口测试
- 必须真实打开浏览器操作页面
- 需要根据截图和页面实际状态判断是否通过

这些要求已经写在：

- [project-understanding.md](../../project-understanding.md)

而当前主推进线又恰好是“验收 / 复核 / 推进门禁一致化”，这条线如果没有浏览器证据，就很容易停留在“代码看起来对了”。

## 当前应该验证的最小闭环

### 1. assistant 回复可见性

需要验证：

- 发送消息后是否真的出现 assistant 回复
- 是否会长期停留在“回复中”而没有结果

### 2. review 后状态变化

需要验证：

- acceptance item 进入 review 后，页面是否正确表现为 `review_pending`
- review 通过后，页面是否正确表现为 `completed` 或等效完成态
- 推荐动作是否随之变化

### 3. 刷新后一致性

需要验证：

- 页面刷新后，最新状态是否仍与后端 snapshot 一致
- 不会回到旧状态或错误上下文

### 4. 继续推进动作

需要验证：

- 当 acceptance / gate 条件满足时，继续推进动作是否真实可用
- 当条件不满足时，是否正确阻断并给出合理提示

## 当前证据状态

目前已知的主要还是代码级证据：

- [acceptance_services.py](../../../agentworld_app/src/agentworld_app/domain/acceptance_services.py)
- [product_processors.py](../../../agentworld_app/src/agentworld_app/runtime/product_processors.py)
- [ChannelDiscussion.tsx](../../../react/src/components/ChannelDiscussion.tsx)

当前仍缺产品级证据：

- 实际操作截图
- review 前后页面对比
- 刷新后页面截图
- 推进动作可用/不可用的页面证据

## 当前建议的验证记录方式

后续如果真正执行浏览器验证，建议每轮最少记录：

1. 测试项目名或测试上下文
2. 操作路径
3. 关键截图文件名
4. 实际观察到的状态变化
5. 与预期不一致的点

这些内容应继续写入新的 L3，而不是回填到 L1 或 state。

## 单元结束状态

这个 L3 的作用不是证明已经验证通过，而是把“当前还缺什么验证”正式落位。

这样下一次有人接手时，不会误把“代码已改”当成“阶段已完成”。

## 下一步建议

当真正开始浏览器验证时，应新增一个新的 L3，记录：

- 实际操作链路
- 截图证据
- 哪些状态已验证闭环
- 哪些状态仍存在偏差

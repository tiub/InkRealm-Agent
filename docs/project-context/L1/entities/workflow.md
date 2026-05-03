# 实体：Workflow

## 它是什么

Workflow 是这个项目里定义“小说创作阶段如何推进”的核心实体。

它不是单个页面流程，而是把：

- 房间阶段
- 阶段产物
- stage gate
- chapter gate
- recommended action

组织成一个稳定推进模型的对象。

核心定义位置：

- [workflow.py](../../../agentworld_app/src/agentworld_app/domain/workflow.py)

## 长期稳定属性

### 阶段序列

当前稳定阶段序列为：

- `stage1_world`
- `stage2_outline`
- `stage3_director`

### 阶段产物映射

当前稳定 requirement 为：

- `stage1_world` → `outline`
- `stage2_outline` → `chapter_plan`
- `stage3_director` → `director_notes`

### Gate 结构

Workflow 至少包含两层门禁：

- `stage_gate`：判断当前阶段产物是否足以完成该阶段
- `chapter_gate`：判断是否可以进入下一章生成

这意味着 Workflow 不只是阶段标签，而是一个真正具备放行/阻断能力的状态机。

## 它在项目中的作用

Workflow 的长期作用是：

- 把房间推进顺序稳定化
- 把 artifact requirement 显式化
- 把质量判断纳入阶段推进
- 给前后端都提供统一的“现在能做什么”依据

没有 Workflow，系统就会退化成“只要生成了点内容就往下走”；而当前项目明确不想这样。

## 它会从什么状态走到什么状态

从整体上看，Workflow 理想上会这样演进：

1. 从世界设定与 canon 确认起步
2. 进入大纲阶段并满足 `outline` 门禁
3. 进入章节计划阶段并满足 `chapter_plan` 门禁
4. 进入导演笔记阶段并满足 `director_notes` 门禁
5. 在 chapter gate 允许时进入章节生成

这个推进过程已经不再只依赖产物存在，还依赖：

- 内容块覆盖度
- 关键词命中
- review 质量评分
- acceptance item 完成情况

## 与其他实体的关系

### 与 Acceptance 的关系

Workflow 负责定义 gate，Acceptance 负责把 gate 缺口落成可讨论、可复核、可完成的对象。

### 与 Review Policy 的关系

review granularity 会影响 workflow 的 stage gate 如何判断质量项是否满足。

### 与 UI 的关系

前端中的 recommended action、阶段状态提示、继续推进按钮，本质上都应由 Workflow 当前状态驱动，而不是由零散页面逻辑单独猜测。

## 当前最需要盯住的变化点

当前最敏感的变化点是：

- stage gate 是否继续强化质量与 review 约束
- chapter gate 是否与 acceptance completed 更深绑定
- recommended action 是否仍能被前端稳定解释
- rollback 是否会改写当前工作流推进语义

## 何时需要继续更新这个实体文档

当以下任一情况出现时，应更新本实体文档：

- 新增或调整房间阶段
- stage requirement 变化
- gate 计算逻辑变化
- recommended action 语义变化
- acceptance 与 workflow 的耦合方式变化

# 当前有效 Workflow 状态

## 主阶段映射

当前项目以三段房间阶段推进：

- `stage1_world` → `outline`
- `stage2_outline` → `chapter_plan`
- `stage3_director` → `director_notes`

定义位置：

- [workflow.py](../../../agentworld_app/src/agentworld_app/domain/workflow.py)

## 当前有效门禁口径

### Stage Gate

当前 stage gate 至少包含这些判断维度：

- 是否存在该阶段要求的 artifact
- artifact 长度是否达到最低要求
- 关键内容块是否被覆盖
- 关键词命中数是否达到阈值
- 质量评分是否达到 `GATE_THRESHOLD = 70`

### Chapter Gate

章节生成门禁依赖：

- `outline`
- `chapter_plan`
- `director_notes`

并会结合是否已有 drafted chapter、是否可使用 fallback artifact 做判断。

## 当前有效理解

当前 workflow 已不再只是“有无产物”判断，而是逐步向“规则通过 + 质量复核通过”的门禁靠拢。

因此，后续任何推进判断都不应只看 artifact 是否存在，还要结合：

- review policy
- quality review 结果
- acceptance checklist 状态是否闭环

## 当前与前端联动的重点

前端如果要正确展示推荐动作，必须与以下状态保持一致：

- 当前房间所属 stage
- 当前 artifact 是否满足 stage requirement
- review 是否通过
- acceptance item 是否已进入 `completed`

## 下一次继续时优先核对

1. `workflow.py` 中 gate 规则是否发生变化
2. acceptance 状态流转是否仍与 gate 口径一致
3. 前端推荐动作是否仍按当前 gate 口径展示

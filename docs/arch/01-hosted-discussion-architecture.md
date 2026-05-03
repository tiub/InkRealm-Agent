# Hosted Discussion Architecture

> 指导 AgentWorld 多 Agent 主持式讨论、质量评估、溯源系统的设计与实现。
> 本文档是后续所有开发的最高参考标准。

---

## 1. 核心设计原则

### 1.1 三个基本假设

| 原则 | 含义 |
|---|---|
| **质量 = 满足用户要求 + 基于约束的合理推演** | 不是关键词命中，不是字数达标，是逻辑自洽且覆盖需求 |
| **讨论是创作过程，文档是创作结果** | 二者解耦，但文档必须可追溯到讨论 |
| **Master Agent 是决策者，不是流程执行器** | 邀请谁、何时收口、如何综合，由 master 判断 |

### 1.2 系统边界

| 系统做 | 系统不做 |
|---|---|
| 提供 hosted discussion 协议和 tool | 替 master 做创作决策 |
| 提供 specialist 知识库和调用机制 | 强制 master 每次都必须邀请 |
| 评估讨论质量并反馈 | 自动打回（评估→反馈→master 决定）|
| 记录 provenance | 校验 provenance 完整性（由评估环节做）|

---

## 2. Agent 角色架构

### 2.1 三个角色层次

```
主持人 (Master Agent / Owner)
  │
  ├── 职责：主持讨论、综合判断、产出文档
  ├── 每个房间一个：world_spirit / outline / director
  └── 决策范围：邀请谁、何时收口、如何推演
         │
    ┌────┴────┐
    │         │
  专家       评审
(Specialist) (Reviewer)
    │         │
    │         └── 职责：评估质量，不参与创作
    │
    ├── historical_consultant：历史边界校验
    ├── character_strategist：角色动机与弧线
    ├── faction_designer：势力结构与利益
    └── location_designer：空间与场景逻辑
```

### 2.2 各角色 prompt 定位

| 角色 | Prompt 核心 |
|---|---|
| **Master** | 决策框架 + 讨论主持协议 + 产出规范 |
| **Specialist** | 领域边界 + 推演方式 + 协作规范 |
| **Reviewer** | 评估标准 + 反馈规范 |

### 2.3 Prompt 组合结构

每个 master agent 的 prompt 由以下层级组合：

```
┌─────────────────────────────────────┐
│ Layer 1: 角色定义                   │ ← 现有，微调
│   你是谁、你的创作领域              │
├─────────────────────────────────────┤
│ Layer 2: 主持讨论协议 (新)          │ ← 新增：本文档第3节
│   自我评估→邀请→引导→合成→产出      │
├─────────────────────────────────────┤
│ Layer 3: 协作与 staffing 规则       │ ← 现有 staffing_guide
│   何时邀请、如何委托                │
├─────────────────────────────────────┤
│ Layer 4: 创作规范                   │ ← 现有 coordination_guide
│   自检、质量意识、交接              │
├─────────────────────────────────────┤
│ Layer 5: 工具文档                   │ ← 现有 tool_memory
│   各 tool 的用法                   │
└─────────────────────────────────────┘
```

---

## 3. Hosted Discussion Protocol（核心）

这是 master agent 在收到 acceptance item 或用户需求时的完整决策和执行协议。

### 3.1 总体流程

```
收到需求 / AcceptanceItem → "discussing"
       │
       ▼
Step 1: 需求分析
       │
       ├── 需求涉及哪些领域？
       ├── 是否有明确约束？
       └── 是否有已知信息可以复用？
       │
       ▼
Step 2: 自我评估
       │
       ├── 知识充足？ → 独立完成，记录跳过原因
       ├── 部分不足？ → 邀请涉及该领域的 specialist
       └── 跨领域复杂？ → 邀请多个 specialist
       │
       ▼
Step 3: 邀请与简报
       │
       ├── 向每位 specialist 发送：需求背景 + 具体问题 + 约束
       └── 避免泛泛的"帮我看看"
       │
       ▼
Step 4: 主持讨论
       │
       ├── 4.1 开场：陈述主题 + 各 specialist 角色
       ├── 4.2 逐一 eliciting：每次聚焦一个角度
       ├── 4.3 连接与碰撞：在 specialist 之间建立对话
       ├── 4.4 识别共识与分歧
       └── 4.5 收敛：总结结论 + 标记未解决问题
       │
       ▼
Step 5: 质量自检
       │
       ├── 是否覆盖所有需求点？
       ├── 推演是否基于约束而非空想？
       ├── 是否有逻辑矛盾？
       └── 是否有明显遗漏？
       │
       ▼
Step 6: 产出文档
       │
       ├── 写 artifact，附带 provenance metadata
       ├── provenance 标明：每条内容来源、对应 agent、关键发言
       └── 提交 reviewer 评估
```

### 3.2 Step 2 详解：自我评估与邀请决策

这是整个系统的**最关键环节**。Master agent 必须能准确判断"什么时候需要谁"。

**评估矩阵：**

```
需求特征                    → 动作
──────────────────────────────────────────────────
单一领域，master 熟悉       → 独立完成，说明跳过原因
涉及历史事件/背景真实性      → 邀请 historical_consultant
涉及角色动机/关系/弧线       → 邀请 character_strategist
涉及势力政治/利益/制度       → 邀请 faction_designer
涉及地理/空间/场景逻辑       → 邀请 location_designer
涉及两个及以上领域           → 邀请对应的多个 specialist
需求模糊或缺乏约束           → 先回问用户明确需求
```

**必须邀请的情形：**
- 需求明确涉及 specialist 专业领域
- artifact 将包含该领域的核心判断
- master 不确定或信息不足

**可不邀请的情形：**
- 需求纯粹是 master 本职领域（如 world_spirit 做世界观核心设定）
- 只是小范围补充或确认
- 必须用一句话说明不邀请的原因

### 3.3 Step 4 详解：讨论主持流程

#### 4.1 开场

Master 向所有受邀 specialist 发送启动消息，包含：
- 讨论主题和背景
- 已经知道的前提（约束条件）
- 希望每个 specialist 重点关注的方面
- 讨论目标（最终要产出什么）

#### 4.2 逐一 Eliciting

Master 每次邀请一位 specialist 发言，聚焦其专业角度：

```
master → character_strategist：
  "这个设定中，项羽的性格矛盾点在于...（角度）
   你认为这种性格在当前局面下会如何影响他的选择？
   需要注意什么才不会让角色行为显得跳跃？"
```

#### 4.3 连接与碰撞

在 specialist 之间建立对话：

```
master → historical_consultant：
  "character_strategist 提到项羽可能会因为自尊而拒绝撤退，
   从历史角度看，这种性格特质在当时是否有现实基础？
   其他统帅在类似局面下通常如何选择？"
```

**碰撞规则**：
- 当 specialist 之间观点冲突时，master 负责识别并引导讨论
- 不强行消除分歧，记录分歧作为备选方案
- 如果分歧涉及关键决策，master 可邀请 reviewer 评估

#### 4.4 收敛

Master 在讨论充分后做总结：
- 已达成共识的结论
- 存在的分歧和备选方案
- 未被解决但需要记录的问题

#### 4.5 讨论轮次限制

- 每次讨论最多 3 轮 specialist 发言
- 第 3 轮后 master 必须收敛
- 如果确实需要更多轮，必须说明理由
- 防止无限讨论

### 3.4 Tool 接口设计

Master 在讨论中使用以下工具：

| Tool | 用途 | 调用时机 |
|---|---|---|
| `convene_discussion` | 创建讨论 session，设定主题 | Step 3 开始 |
| `invite_specialist` | 邀请 specialist 并发出委托 | Step 3 |
| `post_discussion_message` | 在讨论中发言（对所有参与者可见） | Step 4 全程 |
| `conclude_discussion` | 总结并关闭讨论 session | Step 4.4 |
| `save_artifact` | 产出文档（含 provenance metadata） | Step 6 |

每个工具调用的格式规范见下文。

---

## 4. Specialist 协作规范

### 4.1 收到邀请时的行为

Specialist 被 master 邀请时应：
1. 识别被问的具体问题
2. 基于自己的领域知识回答
3. **明确区分"已知事实"和"合理推测"**
4. 如果信息不足以给出可靠判断，**明确指出需要补充什么信息**
5. 不对本专业领域之外的问题做判断

### 4.2 推演原则

- **基于约束**：所有推演必须基于已确认的 canon 或用户给出前提
- **逻辑优先**：创意不能违反故事内部逻辑
- **标记不确定性**：当推演超出已知信息时，标记为"推测"并附理由
- **建设性补充**：发现其他 specialist 遗漏的维度时，主动补充

### 4.3 禁止行为

- 不在本专业领域之外发表意见
- 不对自己没有根据的领域做判断
- 不代替 master 做决策（决策权在 master）
- 不评价其他 specialist 的专业水平

---

## 5. Quality Evaluation System

### 5.1 两阶段评估

```
Phase 1: 讨论质量评估 (Discussion Quality)
  时机：讨论收敛后，文档产出前
  评估者：acceptance_reviewer_agent
  评估内容：
    ├── requirement_coverage: 是否覆盖用户需求 (1-5)
    ├── logical_soundness: 推演是否逻辑自洽 (1-5)
    ├── completeness: 是否有明显遗漏 (1-5)
    ├── extrapolation_quality: 扩展是否合理 (1-5)
    └── specialist_utilization: specialists 使用是否恰当 (1-5)
  
Phase 2: 文档质量评估 (Document Quality)
  时机：文档产出后
  评估者：acceptance_reviewer_agent
  评估内容：
    ├── faithfulness: 是否忠实反映讨论结论 (1-5)
    ├── structure: 结构是否清晰完整 (1-5)
    ├── provenance_completeness: 溯源信息是否完整 (1-5)
    └── readiness: 是否 ready 进入下一环节 (1-5)
```

### 5.2 评分与决策

- 综合评分 = weighted average of dimensions (0-100)
- Threshold: ≥70 通过
- <70 不通过 → 打回 revision

### 5.3 修订回路

```
评估不通过 / 用户不满意
       │
       ▼
AcceptanceItem.status → "revision_needed"
       │
       ▼
创建新 DiscussionSession（revision_of → 原 session）
       │
       ▼
Master 收到 feedback + 原讨论记录
       │
       ▼
重新讨论 → 针对性补齐缺口
       │
       ▼
重新评估
```

**修订触发条件**：
1. 讨论质量评估不通过 (score < 70)
2. 文档质量评估不通过 (score < 70)
3. 用户手动打回（新 API: `reject_acceptance_item`）
4. 后续阶段发现上游缺口

**修订要求**：
- 新 session 的 `revision_of` 指向原 session，形成链
- Master 必须优先处理 feedback 中指出的缺口
- 不能简单重跑一遍同样的讨论

---

## 6. Traceability (Provenance) System

### 6.1 核心概念

每个 artifact 的内容块都要能追溯到：
- 哪个 discussion session 产出
- 哪个 agent 贡献
- 哪些关键发言

### 6.2 数据模型

```python
@dataclass
class SourceProvenance:
    """文档内容的溯源记录"""
    id: str                          # provenance-{uuid}
    project_id: str
    artifact_id: str                 # 关联 artifact
    section_path: str                # 文档中位置，如 "title" / "content_blocks[0].text" / "content_blocks[1].items[0]"
    discussion_session_id: str       # 来源讨论 session
    agent_name: str                  # 贡献 agent
    message_snippet: str             # 关键发言原文（前 200 字）
    contribution_type: str           # direct_quote / summary / derived
    confidence: float                # 0-1（直接引用=1，推演=0.7，综合=0.5）
```

`contribution_type` 含义：

| 类型 | 含义 | 典型 confidence |
|---|---|---|
| `direct_quote` | 直接引用 specialist 发言 | 1.0 |
| `summary` | 综合多个 specialist 观点 | 0.7 |
| `derived` | Master 基于讨论做的进一步推演 | 0.5 |
| `independent` | Master 独立判断，未经讨论 | 0.3 |

### 6.3 记录方式

Master 在调用 `save_artifact` 时，通过 `metadata` 参数传递 provenance：

```json
{
  "provenance": [
    {
      "agent": "historical_consultant",
      "section": "content_blocks[0].text",
      "message_snippet": "项羽起兵时年仅二十四岁...",
      "contribution_type": "direct_quote"
    },
    {
      "agent": "character_strategist",
      "section": "content_blocks[1].text",
      "message_snippet": "项羽的性格矛盾在于...",
      "contribution_type": "summary"
    }
  ]
}
```

`SaveArtifactProcessor` 解析 metadata.provenance → 写入 `source_provenance` 表。

### 6.4 查询接口

```
GET /projects/{id}/artifacts/{aid}/provenance
→ 返回每条 provenance 记录：
  - 内容位置
  - 来源 agent
  - 发言原文
  - 讨论 session 链接
```

---

## 7. 数据模型设计

### 7.1 DiscussionSession

```python
@dataclass
class DiscussionSession:
    """讨论 session，记录一次针对 acceptance item 的完整讨论"""
    session_id: str
    project_id: str
    room_stage: str                  # stage1_world / stage2_outline / stage3_director
    acceptance_item_id: str          # 关联的待办项
    host_agent: str                  # 主持 agent (room owner)
    participants: list[str]          # 受邀 specialist 列表
    status: str                      # inviting / in_progress / concluded / revising
    topic: str                       # 讨论主题
    conclusion_summary: str | None   # master 的总结
    round_count: int                 # 讨论轮次
    revision_of: str | None          # 修订指向（如 revision_needed 时指回原 session）
    created_at: str
    concluded_at: str | None
```

### 7.2 AcceptanceItem 增强

```python
# 现有字段之上增加：
@dataclass
class AcceptanceItem:
    # ... 现有字段 ...
    evaluation_result: dict | None   # {
                                     #   "discussion_score": 85,
                                     #   "dimensions": {"coverage": 4, "logic": 5, ...},
                                     #   "reviewer_feedback": "需要补充...",
                                     #   "evaluated_at": "2026-05-02T10:00:00"
                                     # }
    last_revision_reason: str | None  # 上一次被打回的原因
    revision_history: list[str]       # 修订 session_id 链
```

### 7.3 SourceProvenance

```python
@dataclass
class SourceProvenance:
    id: str                          # provenance-{uuid}
    project_id: str
    artifact_id: str
    section_path: str                # "content_blocks[0].text"
    discussion_session_id: str
    agent_name: str
    message_snippet: str             # 前 200 字
    contribution_type: str           # direct_quote / summary / derived / independent
    confidence: float                # 0.0 - 1.0
```

---

## 8. Prompt Architecture（关键实现）

### 8.1 Master Agent Prompt — 新增"主持讨论协议"层

在现有 `owner_coordination_guide.md` 和 `owner_staffing_guide.md` 之间，新增一个 `hosted_discussion_protocol.md` prompt pack，内容为本文档第 3 节的完整协议。

所有 master agent (`world_spirit_agent` / `outline_agent` / `director_agent`) 的 prompt 中 `{owner_coordination_guide}` 之后插入：

```
{hosted_discussion_protocol}
```

### 8.2 Specialist Prompt — 新增协作规范

在每位 specialist prompt 末尾新增协作规范块（内容见第 4 节）。

### 8.3 Reviewer Prompt 增强

`acceptance_reviewer_agent.md` 增加两阶段评估标准（内容见第 5 节）。

### 8.4 Prompt 文件清单

| 文件 | 动作 | 说明 |
|---|---|---|
| `runtime/prompts/prompt_packs/hosted_discussion_protocol.md` | **新增** | 主持讨论协议（本文档第3节） |
| `runtime/prompts/prompt_packs/specialist_collaboration_protocol.md` | **新增** | Specialist 协作规范 |
| `runtime/prompts/owner_coordination_guide.md` | 增强 | 增加讨论相关规则 |
| `runtime/prompts/owner_staffing_guide.md` | 增强 | 增加 specialist 使用决策矩阵 |
| `runtime/prompts/acceptance_reviewer_agent.md` | 增强 | 增加两阶段评估标准 |
| `runtime/prompts/world_spirit_agent.md` | 微调 | 引用 hosted_discussion_protocol |
| `runtime/prompts/outline_agent.md` | 微调 | 引用 hosted_discussion_protocol |
| `runtime/prompts/director_agent.md` | 微调 | 引用 hosted_discussion_protocol |
| `runtime/prompts/specialists/*.md` | 增强 | 末尾追加协作规范 |

---

## 9. 工具 (Tool) 接口设计

### 9.1 convene_discussion

```
创建讨论 session，设定讨论主题和范围。

输入:
  acceptance_item_id: str       # 关联的待办项
  topic: str                    # 讨论主题
  initial_context: str          # 已知前提和约束
  suggested_specialists: list[str]  # 建议邀请的 specialist 列表

输出:
  discussion_session_id: str    # session ID
  status: str                   # "inviting"

权限: owner agents only
```

### 9.2 invite_specialist

```
邀请 specialist 参与讨论并发出具体委托。

输入:
  discussion_session_id: str    # discussion session
  specialist_name: str          # 要邀请的 specialist
  question: str                 # 具体问题/委托（必须包含：要回答的问题、约束、不要做什么）
  context: str                  # 相关背景信息

输出:
  specialist_reply: str         # specialist 的回复
  agent_name: str               # 回复的 agent 名称

权限: owner agents only
```

### 9.3 post_discussion_message

```
在讨论中发言，对 master 和所有 specialist 可见（为将来广播模式预留）。

输入:
  discussion_session_id: str
  message: str                  # 发言内容
  target_agents: list[str] | None  # 指定可见对象，None=全部

输出:
  message_id: str

权限: master + invited specialists
```

### 9.4 conclude_discussion

```
总结讨论并关闭 session。

输入:
  discussion_session_id: str
  summary: str                  # 总结
  unresolved: list[str] | None  # 未解决的问题

输出:
  status: str                   # "concluded"

权限: owner agents only
```

### 9.5 save_artifact (增强)

```
现有 save_artifact 增加 provenance metadata 支持。

新增 metadata 字段:
  provenance: list[{
    agent: str,
    section: str,
    message_snippet: str,
    contribution_type: str
  }]

Provenance 由 SaveArtifactProcessor 解析后写入 source_provenance 表。
```

---

## 10. 实施路线

### Phase 1 — 数据层 (准备就绪即可开始)

| 任务 | 文件 | 依赖 |
|---|---|---|
| 创建 DiscussionSession 模型 | `models.py` | 无 |
| 创建 SourceProvenance 模型 | `models.py` | 无 |
| 增强 AcceptanceItem (evaluation_result) | `models.py` | 无 |
| 创建 discussion_sessions 表 | `db.py` | 无 |
| 创建 source_provenance 表 | `db.py` | 无 |
| DiscussionSession Repository | `repositories.py` | 数据模型 |
| SourceProvenance Repository | `repositories.py` | 数据模型 |

### Phase 2 — Service 层

| 任务 | 文件 | 依赖 |
|---|---|---|
| DiscussionService (CRUD + 状态流转) | `discussion_services.py` | Phase 1 |
| ProvenanceService (写入 + 查询) | `content_services.py` | Phase 1 |

### Phase 3 — Tool/Processor 层

| 任务 | 文件 | 依赖 |
|---|---|---|
| ConveneDiscussionProcessor | `studio_processors.py` | Phase 2 |
| InviteSpecialistProcessor | `studio_processors.py` | Phase 2 |
| PostDiscussionMessageProcessor | `studio_processors.py` | Phase 2 |
| ConcludeDiscussionProcessor | `studio_processors.py` | Phase 2 |
| SaveArtifactProcessor 增强 (provenance 解析) | `product_processors.py` | Phase 2 |

### Phase 4 — Prompt 层 (最关键)

| 任务 | 文件 | 依赖 |
|---|---|---|
| 创建 hosted_discussion_protocol.md | `runtime/prompts/prompt_packs/` | 无（纯内容） |
| 创建 specialist_collaboration_protocol.md | `runtime/prompts/prompt_packs/` | 无（纯内容） |
| 增强 acceptance_reviewer_agent.md | `runtime/prompts/` | 无（纯内容） |
| 更新 owner_coordination_guide.md | `runtime/prompts/` | 无 |
| 更新 owner_staffing_guide.md | `runtime/prompts/` | 无 |
| 更新各 specialist prompt | `runtime/prompts/specialists/` | 无 |
| 更新 prompt_loader.py (注册新 prompt pack) | `runtime/prompt_loader.py` | 新 prompt 文件 |

### Phase 5 — 集成

| 任务 | 文件 | 依赖 |
|---|---|---|
| 注册新的 Processor 到 build_runtime() | `workspace_factory.py` | Phase 3 |
| 添加讨论工具到 permission 配置 | `agents.py` | Phase 3 |
| Auto-run 集成：讨论触发 | `studio.py` | Phase 3 + 4 |
| API: GET /artifacts/{aid}/provenance | `server.py` | Phase 2 |
| API: reject_acceptance_item | `server.py` | Phase 2 |

### Phase 6 — 测试

| 任务 | 文件 | 依赖 |
|---|---|---|
| Phase 1-5 的对应测试 | `tests/` | 各 Phase |

---

## 11. 关键决策记录 (ADR)

### ADR-1: 顺序邀请而非广播

**决策**: Master 按顺序逐一邀请 specialist，而非同时广播给所有人。

**理由**: 当前 AgentFlow 架构是 packet 点对点路由，不支持天然广播。顺序邀请让 master 每次聚焦一个视角，中间做整合，更适合当前架构。

**如果以后需要**: 可以在 `post_discussion_message` 中通过 `target_agents` 参数预留广播能力，processor 层将来支持并行路由时无需改接口。

### ADR-2: Provenance 通过 metadata 传递而非独立 API

**决策**: Master 在 `save_artifact` 的 `metadata` dict 中嵌入 provenance 数组。

**理由**: 减少一次 round-trip，让 provenance 和 artifact 写入原子化。metadata 已经是自由 dict，扩展无需改接口签名。

### ADR-3: Reviewer 评估不直接修改 acceptance_item 状态

**决策**: `acceptance_reviewer_agent` 只写入评分和反馈，不直接修改 item 状态。状态修改由 master 或 auto-run 系统决定。

**理由**: 保持 reviewer 的独立性 — reviewer 是评估者，不是决策者。这个原则已存在于现有设计中，继续沿用。

### ADR-4: 讨论 session 与会话链分离

**决策**: DiscussionSession 是业务层模型，不直接耦合 AgentFlow 的 chain/packet 机制。

**理由**: 讨论是业务流程概念，chain 是技术实现概念。解耦后：1) 可以独立查询讨论记录；2) chain rollover 不影响讨论跟踪；3) provenance 查询不需要解析 packet 历史。

### ADR-5: 无独立 evaluation agent，复用 acceptance_reviewer_agent

**决策**: 不创建新的 evaluation agent，而是增强现有的 `acceptance_reviewer_agent` 的 prompt。

**理由**: 评估本身就是 reviewer 的职责。创建新 agent 意味着额外的 LLM 调用、额外的 prompt 维护成本。通过 prompt 区分讨论评估和文档评估两个阶段即可。

---

## 12. 不在此架构范围内的内容

以下问题已讨论但明确推迟：

| 内容 | 理由 | 未来可能的方向 |
|---|---|---|
| 用户自定义 stage | 当前 3 个硬编码 stage 是合理默认值 | Stage 配置化，CRUD API |
| 用户自定义 acceptance item | 已有 `create_custom_item` 接口 | 完善 UI 支持 |
| 多 agent 并行讨论 | 架构复杂性高，当前顺序邀请足够 | processor 层支持并行路由 |
| Agent 自动创建 specialist | 已有 `ensure_specialists_for_request` | 增强匹配逻辑 |
| Provenance UI 展示 | 前端工作，先完成后端 API | 前端展示组件 |

---

## 附录 A: 讨论场景示例

### 场景：stage1_world 讨论"项羽的性格设定"

```
1. Master (world_spirit_agent) 收到 acceptance item:
   "设计项羽的核心性格特征，确保与历史背景一致且有戏剧张力"

2. Master 自我评估：
   - 涉及历史背景 → 需要 historical_consultant
   - 涉及角色性格 → 需要 character_strategist
   - → 邀请两个 specialist

3. Master 开场：
   "我们今天要讨论项羽的性格设定。
   已知前提：故事是历史穿越，项羽是主角的学生。
   请 historical_consultant 从历史角度给边界，
   请 character_strategist 从戏剧角度给建议。"

4. Master 邀请 historical_consultant：
   "项羽在历史上的核心性格特征有哪些？
   哪些是公认的，哪些有争议？
   我们如果要改编，哪些不能动？"

5. Master 邀请 character_strategist：
   "基于 historical_consultant 给的边界，
   你认为项羽的性格中哪些矛盾最有戏剧张力？
   作为一个被现代老师教导的项羽，性格会如何变化？"

6. Master 连接：
   "character_strategist 提到'自尊与学习的矛盾'，
   historical_consultant，从历史看项羽是否有过类似的学习/改变经历？
   他的性格有没有弹性空间？"

7. 收敛：
   "总结：我们确认了三点共识...
   还有两个分歧：... 记录为备选方案。
   准备产出 character 设定文档。"
```

---

> 文档版本: v1.0
> 最后更新: 2026-05-02
> 关联: [../project-context/](../project-context/) — 项目上下文

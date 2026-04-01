# 理念
对比于传统的ai agent开发库，我们的库侧重于对于信息的处理，给信息添加元信息，方便后续的处理和分析。强调了信息流的重要性。



# 概念介绍
1、信息包
   - 信息包是信息的最小单位，包含以下字段：

   字段详情：
   - id：信息包唯一标识，格式为「发送者id+信息包类型+时间戳+随机数」
   - sender_id：发送者标识，格式为「发送者name+发送者创建时间+随机数」
   - parent_id：父信息包id，用于关联前置信息包，链的根节点为 None
   - chain_id：链标识，同一链上的所有信息包共享此id
   - content：信息内容，支持 Union[str, dict, bytes] 类型
   - type：信息包类型（call/response/error/normal/stream/interrupt）
   - timestamp：信息时间戳，使用本地时间
   - metadata：元信息，append-only 模式，支持任意 JSON 结构，用于存储额外信息和插件处理标记

1.0.1、信息包不可变性设计
   - 核心字段完全不可变：id、sender_id、parent_id、chain_id、content、type、timestamp，这些字段一旦创建不可修改，保证信息追溯性。
   - metadata 采用 append-only 模式：可以追加新字段（key-value），但不能修改或删除已有字段。这样插件可以在处理过程中添加处理标记（如 memory_loaded、process_time 等），避免频繁创建新包导致信息链膨胀。
   - 如果需要修改核心内容，应创建新包，parent_id 指向原包，形成链式关系。（如修改content字段）

1.1、信息包类型
   - call包：agent调用其他对象的请求包
   - response包：其他对象返回的响应包，包含调用结果或错误信息。
   - error包：调用失败时返回的错误信息包，包含错误码、错误信息等。error包会继续传递，由有错误处理能力的处理器处理。
   - normal包：普通信息包，包含普通信息。
   - stream包：流式信息包，包含流式信息。stream包是中间产物，通常不入库，仅用于实时展示，最终由 normal 包记录完整内容。
   - interrupt包：中断包，用于中断当前处理流程。

1.2、信息链 info chain
   - 链（chain）是指一系列有顺序的信息包的链。通常由一次调用或用户请求开始一条新链。
   - 链上的每一个信息包拥有相同的链id，用于标识这条链，先后顺序是信息包的发送顺序或者说id前后，也就是说父id会排到前面。

1.3、信息树 info tree
   - 树（tree）是指一系列有顺序的信息包的树。通常由一次用户或调用开始，他是多条链的集合，如一个对话窗口中，agent调用了一次工具，调用生成了一条链，这条链会是这个对话信息树的一条链，如果这次工具调用是调用了一个agent，可能再次调用其他工具形成其他链，这样整体就形成了一个信息树。
   - 树上的每一条链通过链的第一个信息包的父信息包id连接到其他链节点。

1.4、信息管理器
   - 使用 SQLite 数据库存储管理所有的信息包。
   - 数据库设计：单表 + 索引优化。信息包的固定必要字段（id、sender_id、parent_id、chain_id、type、timestamp 等）设计为索引，提升查询性能。
   - 查询功能：提供多种维度的查询/筛选功能：
     * 根据信息包的 id、sender_id、parent_id、chain_id、type、timestamp 等维度查询
     * 根据 metadata 进行查询筛选
     * 根据发送顺序进行查询筛选
     * 根据内容进行关键词查询筛选
     * 支持多个查询方法组合查询
   - 事务支持：可选开启事务和并发控制。

2、处理器（Processor）
   - 信息包处理单元，Agent、工具等均继承此类，是用户信息包信息的核心处理单元。

2.1、处理器结构
   - input：接收信息包的接口，用于接收外部信息包。
   - pre_process：预处理函数列表，按添加顺序执行。可返回新包（保持不可变性）或原包（用于记录/打印等不修改包内容的场景）。
   - core_process：处理信息包的核心接口，支持同步和异步两种模式。发出信息包后即完成处理，回流通过回调机制实现，本质上是异步的。
   - post_process：后处理函数列表，按添加顺序执行。用途同 pre_process。
   - output：输出信息包的接口，记录分发的目标处理器列表（to 列表），通过 for 循环依次派发。

2.2、插件（Plugin）
   - 插件是处理器的一种扩展，用于在处理器的处理流程中添加额外的功能，通常实现方式是在preprocess和postprocess中添加对应函数。主要负责核心信息以外的逻辑。

   几个需要预置的插件：
   - 信息包链回流插件：用于将信息包的处理结果整合返回到需求的包当中，通常用于 call 方式调用的返回结果。
     * 机制说明：
       - agent 调用 processor 时，在 call 包的 metadata 中添加 requester 字段记录调用者
       - processor 返回普通包时，回流插件将结果转为 chain 头包的子包
       - 如果 chain 头包是 call 包，则将子包标记为 response 类型
       - 通过修改 output_list 将 response 包回流到调用者 agent
     * 实现细节：
       - CallbackPlugin 在 attach 时自动注入特殊的 post_process
       - Agent.register_call_target() 自动创建并配置 CallbackPlugin
     * 示例：
       - agent.call(weather_tool, "查询北京天气")
       - call 包：标题=天气查询北京
       - weather_tool 返回：天晴
       - 整合后：call=天气查询北京，response=天晴
       - 通过 output_list 回流到 agent
   - 记忆插件：用于记录 agent 的处理历史，让 agent 有记忆功能。通常单位为 chain，当信息包从 input 进入时，插件通过 chain_id 查询链上的所有记录，整合为拥有历史记录的信息包往后发送，同时记录信息包。
   - allmodel 插件：用于等待所有并行 call 完成后再继续。
     * 机制说明：
       - 绑定在 Agent 上（不是 Tool 上）
       - 在 pre_process 中收集 RESPONSE 包
       - 全部到齐时整合为一个聚合包（content 为字符串列表）
       - 未到齐时返回 INTERRUPT 包（原因：等待所有工具调用结果）

2.3、信息流
   - 信息需要通过不同的处理器进行处理，连接不同的处理器形成信息流。
   - 一个处理器信息可以分发给多个处理器，通过 output 的 to 列表实现。
   - 循环调用检测：to() 方法静态分发时进行调用栈检测，避免循环调用。call() 方法无需检测，因为是条件触发不会无限循环。
   - 超时和重试：由各处理器自行控制，可配置处理器级别的超时和重试策略。

   对应使用体验：
   processor1.to([processor2, processor3]) # 将processor1的输出信息包固定分发给processor2和processor3
   agent.call(processor1, "你好") # 对于agent这样有智能，能够自己决策信息处理流向的processor，可以动态调用其他processor处理信息包

2.4、agent
   - agent 是一种特殊的处理器，核心信息处理方法 core_process 由大语言模型 LLM 承担。
   - LLM 接口抽象：统一抽象接口 + 多实现（OpenAI/Anthropic/本地模型等），支持多种 LLM 提供商。
   - call 方法：agent 动态调用其他处理器的请求。call 方法无需在 agent 中等待结果，结果通过回流插件异步返回，可并行 call 多个 processor，每个并行 call 生成独立的链。如需等待全部结果，可创建 allmodel 插件记录拦截等待所有完成后再继续。
   - stream 特性：agent 可流式输出信息包，主要用于信息展示，是区别于普通包的特殊包。流式输出完成后会输出 normal 包，stream 包和 normal 包共享同一个 parent_id。流式包通常不受前后处理函数的影响。
     使用体验：
     agent.to([processor1], stream=True)
   - 并行 call 特性：agent 可同时 call 不同的处理器节点，每个并行 call 生成独立的链。
   - 工具调用：agent 支持 LLM 工具调用（function calling），通过 `@tool` 装饰器定义工具，自动从 docstring 解析工具描述和参数，支持 OpenAI/Anthropic 格式。
     使用体验：
     ```python
     @tool
     def search(query: str, limit: int = 10):
         '''搜索工具
         
         Args:
             query: 搜索关键词
             limit: 返回结果数量
         '''
         return f"搜索 '{query}' 的结果"
     
     agent.register_call_target(SimpleProcessor("search", core_process_func=search))
     # LLM 会自动感知 search 工具并在需要时调用
     ```

2.5、workspace
   - workspace 是一种特殊的处理器，用于管理所有的处理器、插件、信息包、本地文件等资源。
   - 是一系列处理器的工作环境，用于隔绝上下文环境，提供统一的公共资源。
   - 处理器注册：通过显式注册方式，将处理器添加到 workspace。
   - 通信机制：workspace 对其他 workspace 就是一个 processor，通过 call 机制实现跨 workspace 通信。




# 需求确认清单

## 一、信息包基础字段

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 1 | `content` 数据类型是什么？ | A) 字符串  B) JSON/字典  C) 字节流  D) Union[str, dict, bytes] | D |
| 2 | 链的根节点的 `parent_id` 是什么？ | A) null/None  B) 自引用  C) 空字符串 | None |
| 3 | `timestamp` 是否需要时区信息？ | A) UTC 时间戳  B) UTC + 时区名称  C) 本地时间戳 | C |
| 4 | `metadata` 是否支持嵌套结构？ | A) 仅支持扁平原生类型  B) 支持嵌套字典  C) 支持任意 JSON | C |

## 二、处理器流程

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 5 | `pre_process` / `post_process` 返回方式？ | A) 返回新包（不可变设计一致）  B) 修改原包（需同步设计） | 可以返回新包也可以返回原包，比如除了可以修改包以外，还可以记录和打印包内容而不修改包 |
| 6 | `core_process` 是异步还是同步？ | A) 同步  B) 异步(async/await)  C) 两者都支持 | C，两者都支持。发出就不管了，回流和回调类似，也是异步功能。 |
| 7 | 处理器是否需要生命周期管理？ | A) 启动/停止方法  B) 状态管理  C) 自动管理 | C |

## 三、Agent 核心

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 8 | LLM 接口如何抽象？ | A) 统一抽象接口 + 多实现（OpenAI/Anthropic/本地等）  B) 直接绑定特定 API  C) 只支持 OpenAI 兼容接口 | A |
| 9 | `agent.call()` 返回结构是什么？ | A) 完整信息包  B) 仅 content 内容  C) Result + 错误信息分离 | 不需要返回，信息包发出去就好了，如果需要返回，我们可以这样：agent有一个可以call的列表，对于加入列表的processor，添加一个回流插件，将当前agent记录到回流插件当中，当执行call时，将书包的matedata包中添加一个requester字段记录调用者，然后回流插件会自己将结果包回流到对应调用者包，通过调用者agent包的input进入。 |
| 10 | 并行 call 的结果聚合策略？ | A) 等待全部完成  B) 超时机制（可配置秒数）  C) 第一个完成即返回  D) 可配置策略 | 其实从我们上面的描述你就应该有知道call的结果不需要在agent中等待得到，所以必然是一个一个被回流进来，如我们需要等待全部完成，可以创建一个allmodel插件用于记录拦截等待所有完成再继续往下进行 |
| 11 | stream 包和 normal 包如何关联？ | A) 共享同一个 parent_id  B) normal 包 parent_id 指向最后一个 stream 包  C) 独立关联 | A |

## 四、信息管理器

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 12 | SQLite schema 具体设计？ | A) 单表  B) 分表（按 type 或 time）  C) 需要详细索引设计 | C,包有很多固定必要的字段，这些字段很可能被用到查询，所以设计为索引会更加方便查询。 |
| 13 | 大数据量性能考虑？ | A) 分页查询  B) 流式读取  C) 分区存储  D) 暂不考虑 | D |
| 14 | 是否支持事务和并发控制？ | A) 支持  B) 不支持  C) 可选开启 | C |

## 五、信息流控制

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 15 | `to()` 分发给多个处理器的执行顺序？ | A) 并发执行  B) 串行执行  C) 可配置 | 可以用output记录一个to列表，然后for派发 |
| 16 | 如何检测和避免循环调用？ | A) 调用栈检测  B) 最大深度限制  C) 不处理 | A,对于to方法进行检测，call不用他是条件触发的 |
| 17 | 是否有超时机制和重试策略？ | A) 全局配置  B) 处理器级别配置  C) 不支持 | B，由处理器自己控制|

## 六、插件系统

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 18 | 多个插件的执行顺序如何定义？ | A) 固定顺序（按添加顺序）  B) 可配置优先级  C) 并行执行 | A |
| 19 | 插件之间是否需要数据共享机制？ | A) 不需要  B) 通过共享 context  C) 通过 metadata 传递 | A，不需要刻意设计，如果有必要耦合，要么设计为一个插件，要么重新派生一个processor通过self记录 |

## 七、Workspace

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 20 | 处理器如何在 Workspace 中注册？ | A) 显式注册  B) 自动发现  C) 构造函数注入 | A |
| 21 | 多个 Workspace 之间的通信机制？ | A) 不支持  B) 跨 Workspace 调用  C) 通过消息队列 | workspace对于其他workspace就是一个processor |

## 八、技术选型

| # | 问题 | 选项/说明 | 状态 |
|---|------|----------|------|
| 22 | 编程语言选择？ | A) Python  B) TypeScript  C) Go  D) 其他 | A |
| 23 | 测试策略？ | A) pytest  B) unittest  C) 其他 | A |
| 24 | 发布方式？ | A) PyPI/npm 包  B) CLI 工具  C) SDK  D) 全套 | C，SDK 方式发布为 PyPI 包，用户可通过 pip install agentflow 安装 |
| 25 | 性能要求（单链最大信息包数）？ | A) 1000  B) 10000  C) 无限制  D) 待定 | D |

## 九、交付标准

| # | 交付物 | 要求 | 状态 |
|---|--------|------|------|
| 1 | API 文档 | 用 mkdocs + docstring 自动生成，使用 mkdocs-material 主题 | 已确认 |
| 2 | 使用示例 | 独立 examples/ 目录，每个核心功能一个示例文件 | 已确认 |
| 3 | 单元测试 | pytest + coverage 插件，目标覆盖率 80% | 已确认 |
| 4 | 集成测试 | tests/integration/ 目录，模拟完整 Agent 调用流程 | 已确认 |
| 5 | 变更日志 | CHANGELOG.md，按版本记录功能变化 | 已确认 |



# 技术选型

| 项目 | 选择 | 说明 |
|------|------|------|
| 编程语言 | Python | 主开发语言 |
| 测试框架 | pytest | 配合 coverage 插件 |
| 文档生成 | mkdocs + mkdocs-material | docstring 即文档 |
| 发布方式 | PyPI SDK | pip install agentflow |
| LLM 接口 | 统一抽象 + 多实现 | 支持 OpenAI/Anthropic/本地模型等 |

# 开发计划

## Phase 1：核心基础设施
- 信息包（InfoPacket）定义 + 不可变性实现
- ID 生成器
- 信息管理器（SQLite + 索引设计）

## Phase 2：处理器骨架
- Processor 基类 + 生命周期（自动管理）
- pre/post_process 机制（可返回新包或原包）
- core_process（支持同步/异步）
- to() 信息分发（for 循环派发）
- 循环调用检测（调用栈检测）

## Phase 3：Agent 核心
- LLM 接口抽象（统一抽象 + 多实现）
- Agent.call() 实现 + requester 机制
- stream 处理
- 并行 call
- **工具调用系统（Tool Calling）**
  - ToolDefinition / ToolParameter 数据类
  - @tool 装饰器（docstring 自动解析）
  - Docstring Parser（支持多种格式）
  - LLM tools 参数支持
  - Agent 自动收集和传递工具定义

## Phase 4：插件系统
- 信息包链回流插件（通过 output_list 实现回流）
- 记忆插件
- allmodel 插件（并行调用结果聚合）
- 插件顺序（按添加顺序）

## Phase 5：Workspace
- 显式注册机制
- 跨 Workspace 通信（workspace 即 processor）

## Phase 6：工程化
- pytest 测试框架
- mkdocs 文档
- examples 示例
- CHANGELOG



  
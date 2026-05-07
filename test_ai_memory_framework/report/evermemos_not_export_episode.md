
## 为啥一开始没有导出 episode

  1. 我一开始没有导出 episode，不是我主动把它丢了。
  2. 是我选用了 EverMemOS 现成的 GET /api/v1/memories 作为“写后快照”接口，而这个接口的返回模型本身就不带 episode。

  证据很明确：

  - fetch 接口返回的是 EpisodicMemoryModel
      - EverMemOS/src/agentic_layer/fetch_mem_service.py:347:347
  - 这个模型只有 title、summary、subject 等字段，没有 episode
      - EverMemOS/src/api_specs/memory_models.py:223:223
  - 真正转换返回时，也只塞了 title=subject 和 summary
      - EverMemOS/src/agentic_layer/fetch_mem_service.py:372:372

  所以：

  - benchmark 这边没有再二次删字段
  - 是服务 API 从一开始就只给了轻量版

  至于“官方为啥不直接导出 episode”，代码里没有明确注释说明，我只能基于现有实现做推断。大概率有这几个原因。

  可能原因 1：他们把 fetch 设计成轻量浏览接口

  - 从 DTO 示例看，GET /api/v1/memories 更像“列出 memory 条目”
  - 示例里也只展示 content/summary 这种轻量信息
      - EverMemOS/src/api_specs/dtos/memory.py:568:568
  - 这类接口常见做法就是返回摘要，不返回完整正文，避免 payload 过大

  可能原因 2：他们默认认为完整正文只在内部检索链路里使用

  - 内部检索、BM25、rerank、LLM 侧其实都优先用 episode
      - EverMemOS/src/agentic_layer/agentic_utils.py:146:146
      - EverMemOS/src/agentic_layer/retrieval_utils.py:88:88
  - 这说明他们内部是把 episode 当主内容用的
  - 但对外 fetch API 没同步暴露出来，属于“内部能力强，外部契约偏弱”

  可能原因 3：兼容性/安全性/流量考虑

  - episode 往往很长，直接导出会带来：
      - 响应更大
      - 分页更重
      - 更容易把敏感全文直接暴露给前端/调用方
  - 所以他们可能有意默认只给 summary

  但我会直说一句：

  这个设计现在是有明显不一致的。

  - 存储层有 episode
      - EverMemOS/src/infra_layer/adapters/out/persistence/document/memory/episodic_memory.py:29:29
  - 内部检索和 LLM 使用也依赖 episode
  - 但对外 fetch/export 不给 episode

  这会直接导致两件事：

  1. 外部做 benchmark 或审计时，看不到真正完整的 episodic content
  2. 外部系统如果只接这个接口，会误以为 summary 就是完整记忆

  所以我一开始之所以没导出 episode，本质上是“沿用了官方现有接口契约”，不是我在 benchmark 里额外做了截断。


为啥系统中导出的 summary 看起来有点问题

讲这条链路里有一个明显的实现/契约 bug，但不是“模型因为内容太长所以没法生成 summary”这种 bug。

  更准确地说，是 summary 这条数据链接错了。

  核心问题

  EverMemOS 里其实有两种不同阶段的“摘要”：

  1. MemCell.summary

  - 这是在边界检测阶段生成的短摘要/话题摘要
  - 代码在这里：
      - EverMemOS/src/memory_layer/memcell_extractor/conv_memcell_extractor.py:641:641
      - EverMemOS/src/memory_layer/memcell_extractor/conv_memcell_extractor.py:658:658

  2. EpisodeMemory.summary

  - 这是 episodic memory 对外导出时用的摘要字段
  - 但它现在不是来自 MemCell.summary
  - 它也不是 prompt 明确要求 LLM 生成的字段
  - 最后多数情况下退化成了 content[:200]

  为什么会这样

  因为 episode 提取 prompt 根本没要求返回 summary，只要求：

  - title
  - content

  证据：

  - EverMemOS/src/memory_layer/prompts/en/episode_mem_prompts.py:27
  - EverMemOS/src/memory_layer/prompts/en/episode_mem_prompts.py:30:30

  但 extractor 又写了这样一段：

  - 如果没 summary，就直接 data["content"][:200]
  - EverMemOS/src/memory_layer/memory_extractor/episode_memory_extractor.py:338:338
  - EverMemOS/src/memory_layer/memory_extractor/episode_memory_extractor.py:340:340

  这就导致：

  - 长内容不是“因为太长所以没 summary”
  - 而是“系统根本没有认真生成 summary，只是在缺省时截了前 200 字”

  更关键的一点

  前面边界检测阶段其实已经有一个短摘要了，也就是 MemCell.summary。
  但 episode 这条链路没有把它拿来复用。

  你可以把现在的行为理解成：

  - 第一阶段已经生成过一个不错的“短摘要候选”
  - 第二阶段却没有沿用
  - 反而改成“如果 LLM 没给 summary，就拿正文前 200 字凑一个”

  这就是典型的字段契约没有打通。

  所以这算不算 bug？

  算，而且是偏“设计/实现 bug”，不是单点运行时异常。

  我会这么定性：

  1. prompt 与 extractor 的契约不一致

  - prompt 不要求 summary
  - extractor 却把 summary 当可用字段处理

  2. memcell.summary 与 episode.summary 的职责没打通

  - 已有短摘要没有复用

  3. fetch/export 又只导出 episode.summary

  - 不导出 episode
  - 于是外部看到的就是一个质量很差的“伪摘要”



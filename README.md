# 游戏攻略智能问答应用

基于 Python + Flet 开发的本地 GUI RAG 应用，面向游戏 Wiki 与用户自定义攻略文档构建可隔离的知识库问答系统。项目支持从 MediaWiki API、用户上传 `.txt` / PDF 文档加载知识内容，并使用 ChromaDB 进行本地向量存储，SQLite 持久化知识库元数据、文档记录、聊天历史与引用来源。

## 功能特性

- **MediaWiki 知识库加载**：从灰机 Wiki 首页数据中解析游戏条目，仅加载“网游与手游 / 单机与桌游”分类下的游戏，并同步游戏图标、站点介绍和攻略页面内容。
- **自定义文档知识库**：支持新建知识库、批量上传 `.txt` / PDF 攻略文档、删除指定文件、删除整个知识库。
- **多知识库隔离**：每个游戏或自定义文档库独立使用一个 ChromaDB collection，避免不同游戏之间的检索结果互相污染。
- **本地 RAG 问答**：完成文档清洗、chunk 切分、Embedding、向量检索、Prompt 构建、LLM 回答生成与引用追踪。
- **引用来源展示**：回答中的参考资料会持久化到 SQLite，切换页面后仍可通过折叠面板查看来源。
- **加载与删除保护**：支持加载进度提示、删除确认、失败回滚和 ChromaDB 向量目录清理。
- **测试知识库**：内置小型测试用例，便于在不消耗大量 Embedding 额度的情况下验证问答流程。

## 技术栈

- **开发语言**：Python
- **桌面 GUI**：Flet
- **向量数据库**：ChromaDB
- **元数据存储**：SQLite
- **知识源接入**：MediaWiki API、自定义 `.txt` / PDF 文档
- **文档解析**：BeautifulSoup、lxml、pypdf
- **模型接入**：OpenAI-compatible API、DeepSeek API、LM Studio 本地 Embedding
- **默认 Embedding**：`text-embedding-bge-m3`
- **测试框架**：pytest

## 核心技术点

### 优化 RAG 检索与引用展示链路

完成文档清洗、基于段落边界的规则化 chunk 切分、向量入库、相似度检索、LLM 生成与引用追踪流程。攻略正文默认切分为 **600-1000 字符** chunk，超长段落采用 **1000 字符滑窗**，并保留 **150 字符 overlap**，降低上下文断裂风险。

针对 ChromaDB cosine / legacy L2 距离差异优化相似度换算，并将回答引用持久化到 SQLite，保证切换页面后仍可展开查看参考资料来源。

### 设计 ChromaDB 多游戏数据隔离方案

基于 ChromaDB 为每个游戏或自定义知识库建立独立 collection，实现攻略向量数据、聊天上下文和引用来源隔离。支持知识库加载、删除、失败回滚与向量目录清理，避免错误数据残留和跨游戏检索污染。

### 自研轻量 RAG Pipeline

项目未依赖 LangChain 等上层编排框架，独立实现 MediaWiki / 文档加载、正文清洗、chunk 切分、Embedding、ChromaDB 检索、Prompt 构建、LLM 生成与引用追踪。

单个 Wiki 游戏默认最多发现和加载 **40 个候选攻略页面**，Embedding 写入按 **10 条一批**处理，以适配部分 Embedding API 的 batch size 限制。

### 实现自定义文档知识库管理能力

支持用户新建知识库、批量上传 `.txt` / PDF 攻略文档、删除指定文件与删除整个知识库。通过 SHA256 实现文件级与 chunk 级去重，避免重复上传造成无效向量写入，并通过 GUI 提示用户按主题分类整理文档以提升 RAG 检索效果。

### 提升本地 GUI 应用稳定性与可用性

基于 Flet 实现知识库分区、加载进度提示、删除确认、Markdown 回答渲染、参考资料折叠展示和聊天历史恢复。修复 SQLite 跨线程访问、Embedding batch 限制、ChromaDB 删除残留、LLM 502 错误提示等问题，并编写 80+ 条 pytest 测试覆盖核心存储、检索和界面行为。

## 项目结构

```text
huiji-wiki-gameRag/
├── src/game_rag_app/
│   ├── app.py                  # Flet 应用入口
│   ├── rag/                    # RAG 核心逻辑
│   │   ├── chunking.py          # 文本清洗、切分、SHA256 指纹
│   │   ├── config.py            # 模型与路径配置
│   │   ├── models.py            # Embedding / LLM 客户端
│   │   ├── prompts.py           # 问答 Prompt
│   │   ├── retrieval.py         # 检索与回答生成
│   │   └── vector_store.py      # ChromaDB 封装
│   ├── sources/                # 知识源接入
│   │   ├── documents.py         # txt / PDF 文档处理
│   │   └── mediawiki.py         # MediaWiki 数据发现、清洗、索引
│   ├── storage/                # SQLite 存储层
│   └── ui/                     # Flet 页面与控制器
├── tests/                      # pytest 测试
├── scripts/                    # Smoke test 脚本
├── data/                       # 本地数据库与向量库数据
└── pyproject.toml
```

## 本地运行

### 1. 创建虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. 安装依赖

```powershell
pip install -e ".[dev]"
```

### 3. 配置模型环境变量

默认 Embedding 使用 LM Studio 的 OpenAI-compatible 接口：

```powershell
$env:LM_API_KEY="your-lm-api-key"
$env:LM_BASE_URL="http://localhost:1234/v1"
$env:LM_EMBEDDING_MODEL="text-embedding-bge-m3"
```

问答模型默认使用 DeepSeek API：

```powershell
$env:DEEPSEEK_API_KEY="your-deepseek-api-key"
```

也可以使用本地 Hash Embedding 进行流程测试，避免消耗模型额度：

```powershell
$env:GAME_RAG_EMBEDDING_PROVIDER="local-hash"
```

### 4. 启动应用

```powershell
$env:PYTHONPATH="src"
python -m game_rag_app.app
```

## 测试

运行完整测试：

```powershell
python -m pytest -q
```

运行灰机 Wiki 加载 smoke test：

```powershell
$env:PYTHONPATH="src"
python scripts\smoke_huiji.py
```

## 数据存储

默认数据写入 `data/` 目录：

- `data/app.sqlite3`：知识库元数据、文档记录、chunk 记录、聊天历史、引用来源
- `data/chroma/`：ChromaDB 向量库数据

删除知识库时，应用会同步删除 SQLite 中的元数据、文档记录、聊天记录和 ChromaDB 中对应 collection，并清理未被引用的向量目录。

## 设计取舍

本项目选择自研轻量 RAG Pipeline，而不是直接使用 LangChain。主要原因是项目的数据源和业务状态高度定制，包括 MediaWiki 页面过滤、灰机 Wiki 分类加载、游戏知识库隔离、GUI 加载状态、失败回滚、引用持久化和 ChromaDB 删除清理。自研流程可以更精确地控制每个环节，也更方便定位检索质量、数据污染和状态同步问题。

## 当前限制

- 网页爬取入口已在界面中预留，具体爬取逻辑暂未实现。
- MediaWiki 站点访问可能受 Cloudflare 或目标站点策略影响，项目优先使用可访问的 API 与静态首页数据。
- 问答质量依赖本地 Embedding 模型、DeepSeek API 可用性和加载文档质量。

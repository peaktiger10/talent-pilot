# 才舵（TalentPilot）— 系统架构文档

| 文档属性 | 内容 |
| :--- | :--- |
| **关联需求** | [PRD.md](file:///c:/Users/wei/Desktop/hr（ai）/PRD.md)（v1.0 MVP 基线） |
| **文档版本** | v1.0 |
| **架构定位** | 面向单企业内部 HR 使用的 Web 端模块化单体 + 异步任务架构 |

---

## 1. 架构目标与核心约束

本架构严格围绕 `PRD.md` 中的业务闭环与 **Human-in-the-loop** 原则设计，重点解决以下工程问题：

1. **异步长任务高可靠**：批量简历解析（单次最多 50 份）、长音频转写（最长 120 分钟）、大模型结构化评估均属于耗时任务，需与主交互链路解耦，提供实时进度反馈与断点重试。
2. **人机协同状态强一致**：系统严格限制**只有 HR 人工操作接口**才能变更候选人状态（严禁 AI 任务回调直接修改候选人淘汰/推进状态）；同时保留 AI 原始输出与 HR 修订版本，支持可追溯与采纳率统计。
3. **高敏数据隐私与合规**：简历与面试录音属于个人敏感信息，需保障传输加密、存储加密、日志脱敏及候选人数据“一键彻底删除”能力。
4. **轻量起步、平滑演进**：首期采用低运维成本的模块化架构，同时为 V1.1（用人部门分享链接）、V1.2（渠道同步）、V2.0（实时 AI 初面与人才库检索）预留扩展边界。

---

## 2. 推荐技术栈选型

| 层次 | 推荐技术 | 选型理由 |
| :--- | :--- | :--- |
| **Web 前端** | React / Next.js + TypeScript + Tailwind CSS | 组件生态完善，适合复杂表格看板、富文本/Markdown 编辑器及异步进度展示。 |
| **后端主服务** | Python + **FastAPI** | 异步 I/O 性能优秀；与简历解析（PyMuPDF / python-docx）、音频处理（FFmpeg）、AI SDK 生态天然契合。 |
| **异步任务队列** | **ARQ / Celery + Redis** | 稳定承接简历批量解析、ASR 转写、LLM 生成队列，支持任务优先级、超时重试与进度状态查询。 |
| **关系型数据库** | **PostgreSQL 15+** | 事务强一致保障状态机；原生 `JSONB` 非常适合存储灵活的评分卡、结构化简历与评估报告。 |
| **对象存储** | **MinIO / S3 兼容存储** | 存储原始简历（PDF/Word/图片）、面试录音及导出的报告文件，支持服务端加密（SSE）。 |
| **AI 能力层** | 统一 **Model Gateway** 抽象 | 解耦具体模型供应商：LLM（支持结构化 JSON 输出的主流大模型）、ASR（支持说话人分离与时间戳）、OCR（扫描件识别）。 |
| **文档导出** | WeasyPrint / Playwright（PDF）+ `python-docx`（Word） | 保证导出 PDF 与 Word 的排版一致性与可二次编辑性。 |

---

## 3. 系统总体架构

```mermaid
flowchart TB
    subgraph Client["前端展示层 (Web SPA)"]
        UI_Job["岗位与评分卡管理"]
        UI_Resume["简历批量上传与初筛看板"]
        UI_Interview["会前提纲 & 会后录音/纪要"]
        UI_Report["评估报告编辑与导出"]
    end

    subgraph Gateway["接入与网关层"]
        Nginx["HTTPS / TLS 1.3 反向代理"]
        Auth["HR 身份认证与会话校验"]
    end

    subgraph Backend["核心业务服务层 (FastAPI 模块化单体)"]
        Svc_Job["岗位与 Scorecard 服务"]
        Svc_Cand["候选人状态机服务 (Human-only 变更)"]
        Svc_Resume["简历管理与查重服务"]
        Svc_Interview["面试辅助服务"]
        Svc_Report["评估报告与导出服务"]
        Svc_Audit["审计与数据清理服务"]
    end

    subgraph Async["异步计算层 (Redis + Worker)"]
        Q_Resume["简历解析与匹配队列"]
        Q_ASR["音频预处理与 ASR 队列"]
        Q_LLM["提纲与评估报告生成队列"]
    end

    subgraph AI["AI 能力抽象层 (Model Gateway)"]
        LLM["LLM 适配器 (JSON Schema 约束)"]
        ASR["ASR 适配器 (说话人分离 + 时间戳)"]
        OCR["OCR / 文档解析引擎"]
    end

    subgraph Storage["数据与存储层"]
        PG[("PostgreSQL (业务数据 + JSONB)")]
        Redis[("Redis (任务队列 + 进度缓存)")]
        OSS[("加密对象存储 (简历/录音/导出件)")]
    end

    Client --> Nginx --> Auth --> Backend
    Backend --> PG
    Backend --> OSS
    Backend --> Redis
    Backend --> Async
    Async --> AI
    Async --> PG
    Async --> OSS
```

---

## 4. 核心模块职责与设计要点

### 4.1 岗位与评分卡服务（Job & Scorecard）
* **职责**：管理岗位生命周期（草稿 / 启用 / 归档），调用 LLM 根据岗位简述生成结构化 JD 与 3～6 维度的评分卡（含权重与高/中/低分锚点）。
* **关键设计**：
  * 评分卡在数据库中以版本化 `JSONB` 存储，确保“在某岗位评分卡修改前已生成的筛选/评估结果”仍可追溯当时依据的标准版本。
  * 若 HR 修改已启用岗位的评分卡并确认“重新评估”，系统仅对 `待筛选` 状态的候选人重新触发匹配打分，不覆盖已人工决策的历史记录。

### 4.2 简历解析与智能初筛服务（Resume Pipeline）
* **职责**：承接 HR 批量上传（≤ 50 份/批，≤ 20MB/份），完成文本提取、信息结构化、去重检测与人岗匹配。
* **关键设计**：
  * **多格式解析流水线**：优先使用原生文本提取（PDF/DOCX），若判定为扫描件或图片（PNG/JPG），自动路由至 OCR 引擎；加密/损坏文件捕获异常并标记单文件失败，不阻塞整批任务。
  * **去重机制**：提取 `姓名 + 手机号/邮箱` 生成查重索引，命中同岗位已有候选人时返回冲突提示，由 HR 决定覆盖或保留。
  * **AI 输出约束**：AI 仅写入 `ai_match_score`、`ai_recommend_level`、`highlights`、`risks` 字段，**绝不修改 `candidate.status`**。

### 4.3 候选人状态机服务（Candidate State Machine）
* **职责**：集中管控候选人状态流转，作为 **Human-in-the-loop** 的核心防线。
* **状态流转**：`待筛选` → `初筛通过（待面试）` → `已生成评估报告` → `推进复试` / `拟录用` / `已淘汰`（支持从 `已淘汰` 人工恢复）。
* **强校验**：所有状态变更接口必须校验当前操作人为已登录的 HR 用户，并记录操作前/后状态与可选淘汰原因至审计日志。

### 4.4 面试辅助服务（会前 + 会后异步模式）
* **会前（提纲生成）**：当候选人进入 `初筛通过（待面试）` 后，结合「岗位评分卡 + 简历疑点/风险项」生成结构化面试提纲（破冰、疑点核查、核心能力追问），支持 HR 增删改与排序。
* **会后（录音转写与纪要）**：
  * 支持最大 200MB / 120 分钟音频上传（`MP3/WAV/M4A`）；Worker 先用 FFmpeg 进行格式标准化与静音切片，再调用支持说话人分离（Diarization）的 ASR 服务，输出带时间戳的对话片段列表。
  * 转写失败时降级：保留任务状态并引导 HR 直接输入或补充文字纪要，保证后续报告生成不被阻塞。
  * 支持 HR 在前端直接编辑修正 ASR 错别字后再触发评估报告生成。

### 4.5 评估报告与导出服务（Evaluation & Export）
* **职责**：综合「评分卡 + 简历 + 校对后的转写/文字纪要」生成结构化评估报告，支持在线编辑与一键导出。
* **双版本留存**：
  * `ai_draft_json`：保存 AI 原始生成内容（只读），用于追溯与统计 AI 采纳率。
  * `final_content_json`：初始化为 `ai_draft_json` 的副本，HR 的所有分数调整、评语修改、终审意见均写入此字段，并标记 `is_human_reviewed = true`。
* **一键导出**：基于 `final_content_json` 渲染生成 **PDF**（固定版式）、**Word（`.docx`）** 与 **Markdown 文本**。

---

## 5. 关键业务时序设计

### 5.1 批量简历上传与异步匹配时序

```mermaid
sequenceDiagram
    actor HR
    participant Web as Web 前端
    participant API as FastAPI 后端
    participant OSS as 加密对象存储
    participant Queue as Redis 任务队列
    participant Worker as 解析 Worker
    participant AI as OCR / LLM

    HR->>Web: 拖拽上传批量简历 (≤50份)
    Web->>API: POST /jobs/{id}/resumes/batch
    API->>OSS: 加密存储原始文件
    API->>Queue: 入队 N 个解析匹配任务 (返回 batch_id)
    API-->>Web: 返回 batch_id 与初始任务列表

    loop 进度轮询 / SSE 推送
        Web->>API: GET /batches/{batch_id}/status
        API-->>Web: 返回各文件状态 (排队/解析中/成功/失败)
    end

    par Worker 并发消费
        Worker->>OSS: 读取文件
        Worker->>AI: 文本提取 / OCR + 结构化抽取
        AI-->>Worker: 返回候选人基础信息
        Worker->>AI: 结合岗位 Scorecard 进行人岗匹配
        AI-->>Worker: 返回评分、亮点、风险项
        Worker->>API: 写入 DB (候选人状态保持 "待筛选")
    end

    HR->>Web: 人工复核 AI 理由，手动勾选通过/淘汰
    Web->>API: PATCH /candidates/{id}/status
```

### 5.2 会后录音转写与评估报告生成时序

```mermaid
sequenceDiagram
    actor HR
    participant Web as Web 前端
    participant API as FastAPI 后端
    participant OSS as 加密对象存储
    participant Worker as ASR / LLM Worker
    participant AI as ASR / LLM 网关

    HR->>Web: 上传面试录音 (或填写文字纪要)
    Web->>API: POST /candidates/{id}/interview-records
    API->>OSS: 加密存储音频文件
    API->>Queue: 入队 ASR 转写任务
    Worker->>OSS: 拉取音频并 FFmpeg 预处理
    Worker->>AI: 调用 ASR (说话人分离 + 时间戳)
    AI-->>Worker: 返回转写片段 JSON
    Worker->>API: 保存转写结果，通知前端可校对

    HR->>Web: 核对/修正转写文本，点击「生成评估报告」
    Web->>API: POST /candidates/{id}/evaluation-reports
    API->>Queue: 入队评估报告生成任务
    Worker->>AI: 输入 Scorecard + 简历 + 面试记录
    AI-->>Worker: 返回带证据引用的结构化报告 JSON
    Worker->>API: 写入 ai_draft_json 与 final_content_json
    HR->>Web: 在线修改评分/评语并一键导出 PDF/Word/MD
```

---

## 6. 核心数据模型设计

### 6.1 实体关系图（ER Diagram）

```mermaid
erDiagram
    JOBS ||--o{ CANDIDATES : "contains"
    CANDIDATES ||--o{ RESUMES : "has"
    CANDIDATES ||--o| INTERVIEW_GUIDES : "has"
    CANDIDATES ||--o{ INTERVIEW_RECORDS : "has"
    CANDIDATES ||--o| EVALUATION_REPORTS : "has"
    CANDIDATES ||--o{ AUDIT_LOGS : "tracks"

    JOBS {
        uuid id PK
        string title
        text jd_content
        jsonb scorecard_json
        int scorecard_version
        string status "draft|active|archived"
        timestamp created_at
    }

    CANDIDATES {
        uuid id PK
        uuid job_id FK
        string name
        string phone
        string email
        string status "pending_screen|to_interview|evaluated|next_round|offer|rejected"
        string reject_reason
        timestamp updated_at
    }

    RESUMES {
        uuid id PK
        uuid candidate_id FK
        string file_key
        string file_type
        string parse_status "queued|processing|success|failed"
        jsonb parsed_profile_json
        int ai_match_score
        string ai_recommend_level
        jsonb ai_match_detail_json
    }

    INTERVIEW_GUIDES {
        uuid id PK
        uuid candidate_id FK
        jsonb questions_json
        boolean is_edited
    }

    INTERVIEW_RECORDS {
        uuid id PK
        uuid candidate_id FK
        string audio_file_key
        string asr_status "none|processing|success|failed"
        jsonb transcript_json "含 speaker 与 timestamp"
        text manual_notes
    }

    EVALUATION_REPORTS {
        uuid id PK
        uuid candidate_id FK
        int scorecard_version
        jsonb ai_draft_json
        jsonb final_content_json
        boolean is_human_reviewed
        text hr_final_comment
    }

    AUDIT_LOGS {
        uuid id PK
        uuid operator_id
        string target_type
        uuid target_id
        string action
        jsonb diff_json
        timestamp created_at
    }
```

---

## 7. AI 工程化与质量保障

1. **结构化输出与证据强约束**：
   * 通过 LLM 的 `JSON Schema / Structured Outputs` 严格约束返回格式；要求每个维度的评分必须返回 `evidence_quotes` 数组（引用简历原文或 `[HH:MM:SS 候选人原话]`）。
   * 若面试记录与简历中均无相关依据，Prompt 强制模型输出 `score: null` 并标注 `“本次未考察/信息不足”`，禁止臆测打分。
2. **公平性与反偏见防护**：
   * 在进入简历匹配与评估 Prompt 前，系统层可对非必要的敏感人口学特征（如性别、年龄、婚育、籍贯等）做 Prompt 级屏蔽或声明忽略指令，确保评估仅围绕岗位胜任力展开。
3. **容错与降级**：
   * LLM / ASR 调用配置指数退避重试（如最多 3 次）与超时熔断；任务失败时保留上下文与已上传文件，支持前端单点重试。

---

## 8. 安全、隐私与合规设计

1. **传输与存储安全**：全站强制 HTTPS（TLS 1.3）；对象存储中的简历与录音开启服务端加密（AES-256），数据库敏感字段（手机号、邮箱）支持应用层加密或脱敏展示。
2. **日志脱敏**：后端应用日志与 AI 调用链路日志严禁打印完整简历正文、手机号、身份证号及完整录音转写文本。
3. **数据生命周期与彻底删除**：提供「删除候选人」接口，触发事务级联动清理：删除 `CANDIDATES` 及关联表记录 → 异步调用对象存储物理删除原始简历、录音及导出缓存 → 仅保留不含个人身份信息的匿名化审计记录。

---

## 9. 部署与后续演进建议

* **MVP 部署方案**：采用 Docker Compose 单机或轻量云主机容器化部署（`Nginx` + `FastAPI` + `Worker` + `PostgreSQL` + `Redis` + `MinIO`），运维复杂度低，适合首期快速验证业务闭环。
* **V1.1+ 演进预留**：
  * **轻量用人部门协同**：在 `EVALUATION_REPORTS` 上增加临时签名 Token（带过期时间与访问密码），即可无需改造核心架构直接开放只读分享页与“同意/拒绝复试”按钮。
  * **V2.0 实时 AI 初面与人才库**：可在网关层平滑接入 WebSocket 服务承接实时音视频流，并在 PostgreSQL 中启用 `pgvector` 插件实现历史候选人简历向量检索与人才库盘活。

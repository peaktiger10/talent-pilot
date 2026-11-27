# 才舵 (TalentPilot) — AI 智能招聘辅助工作台

基于 [PRD.md](./PRD.md) 与 [ARCHITECTURE.md](./ARCHITECTURE.md) 构建的 **Human-in-the-loop** AI 招聘辅助工作台 MVP。

## 核心特性
- **岗位管理与 JD / 评分卡生成**：输入岗位简述，AI 生成结构化 JD 与 3~6 维度评分卡（权重总和 100% + 高/中/低分锚点），支持版本化管理与 HR 编辑确认。
- **简历批量上传与智能初筛**：支持 PDF / DOCX / 图片批量上传（≤50份/批），异步解析、查重检测（姓名+手机/邮箱）、人岗匹配评分与证据亮点/风险提示。AI 绝不自动淘汰，所有状态流转由 HR 人工触发。
- **面试辅助（会前 + 会后）**：
  - 会前：基于评分卡与简历疑点生成千人千面面试提纲，支持增删改与排序。
  - 会后：支持音频上传（MP3/WAV/M4A）异步 ASR 转写（含说话人分离与时间戳）及文字纪要录入，支持转写文本人工校对。
- **面试评估报告与一键导出**：综合评分卡、简历与面试记录生成带证据引用的结构化报告，保留 AI 初稿与 HR 终审版本，支持一键导出 **PDF / Word (.docx) / Markdown**。
- **隐私与合规**：Prompt 级反偏见约束、日志脱敏、支持候选人及关联文件一键彻底删除。

## 目录结构
```
├── backend/                 # FastAPI 后端 + 异步 Worker + Model Gateway
│   ├── app/
│   │   ├── api/             # REST API 路由
│   │   ├── core/            # 配置、安全、日志脱敏
│   │   ├── db/              # 数据库连接与 ORM 模型
│   │   ├── services/        # 业务逻辑、状态机、文档解析、导出、AI 网关
│   │   └── workers/         # 异步任务处理（支持 Redis/ARQ 与本地内存队列双模式）
│   └── tests/               # pytest 自动化测试
├── frontend/                # Next.js + TypeScript + Tailwind CSS 前端工作台
├── docker-compose.yml       # PostgreSQL + Redis + MinIO + Backend + Frontend 一键编排
└── .env.example             # 环境变量模板
```

## 快速启动

### 方式一：本地开发模式（零外部依赖即可体验全流程）
默认配置下，后端自动使用本地 SQLite、本地加密目录存储、进程内异步任务队列，以及内置 **AI 演示/降级引擎**（配置 `OPENAI_API_KEY` 后自动切换为真实大模型调用）。

1. **启动后端**：
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```
2. **启动前端**：
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. 访问 `http://localhost:3000`。

### 方式二：Docker Compose 生产/完整架构模式
```bash
cp .env.example .env
docker compose up -d --build
```
包含 PostgreSQL 15、Redis、MinIO、FastAPI、ARQ Worker 与 Next.js 前端。

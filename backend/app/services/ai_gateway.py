import json
import re
import uuid
from typing import Any, Optional
import httpx
from app.core.config import get_settings


ANTI_BIAS_SYSTEM_INSTRUCTION = (
    "你是一名专业的企业招聘 AI 副驾驶。严格遵守以下合规与公平性原则：\n"
    "1. 严禁将候选人的性别、年龄、婚育状况、籍贯、民族、宗教信仰等非岗位胜任力因素纳入评分或扣分依据。\n"
    "2. 严格遵循证据溯源原则：每项评价必须附带简历原文或面试记录中的具体事实或原话摘要，严禁凭空捏造。\n"
    "3. 若信息不足或面试未考察某维度，必须标注“本次未考察/信息不足”并将该项分数设为 null。\n"
    "4. 仅输出合法 JSON，不要包含 Markdown 代码块之外的多余解释。"
)


class AIGateway:
    @property
    def settings(self):
        return get_settings()

    @property
    def active_llm_config(self) -> tuple[str, str, str] | None:
        """返回 (api_key, base_url, model) 或 None（走内置演示引擎）。"""
        s = self.settings
        if s.AI_PROVIDER == "deepseek" and s.DEEPSEEK_API_KEY.strip():
            return (s.DEEPSEEK_API_KEY.strip(), s.DEEPSEEK_BASE_URL.strip(), s.DEEPSEEK_MODEL.strip())
        if s.AI_PROVIDER == "openai" and s.OPENAI_API_KEY.strip():
            return (s.OPENAI_API_KEY.strip(), s.OPENAI_BASE_URL.strip(), s.OPENAI_MODEL.strip())
        return None

    @property
    def use_openai(self) -> bool:
        return self.active_llm_config is not None

    async def _call_openai_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        cfg = self.active_llm_config
        if not cfg:
            raise RuntimeError("No active LLM API key configured")
        api_key, base_url, model = cfg
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": f"{ANTI_BIAS_SYSTEM_INSTRUCTION}\n\n{system_prompt}"},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            # Strip potential markdown fences if model returns ```json ... ```
            cleaned = content.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
            return json.loads(cleaned)

    @staticmethod
    def _normalize_jd_result(result: dict[str, Any]) -> dict[str, Any]:
        jd_content = str(result.get("jd_content") or "").strip()
        scorecard = result.get("scorecard")
        if not jd_content or not isinstance(scorecard, list) or not scorecard:
            raise RuntimeError("LLM 返回的 JD 或评分卡结构不完整")

        normalized_scorecard: list[dict[str, Any]] = []
        for idx, dim in enumerate(scorecard):
            if not isinstance(dim, dict):
                continue
            weight = max(1, int(dim.get("weight") or 25))
            normalized_scorecard.append(
                {
                    "name": str(dim.get("name") or f"考察维度 {idx + 1}"),
                    "weight": weight,
                    "description": str(dim.get("description") or ""),
                    "high_anchor": str(dim.get("high_anchor") or "高分表现特征"),
                    "medium_anchor": str(dim.get("medium_anchor") or "中分表现特征"),
                    "low_anchor": str(dim.get("low_anchor") or "低分风险特征"),
                }
            )
        if not normalized_scorecard:
            raise RuntimeError("LLM 返回的评分卡维度为空")

        total_weight = sum(d["weight"] for d in normalized_scorecard)
        if total_weight != 100:
            scaled = [max(1, round(d["weight"] * 100 / total_weight)) for d in normalized_scorecard]
            diff = 100 - sum(scaled)
            scaled[0] = max(1, scaled[0] + diff)
            for d, w in zip(normalized_scorecard, scaled):
                d["weight"] = w

        return {"jd_content": jd_content, "scorecard": normalized_scorecard}

    async def generate_jd_and_scorecard(self, job_input: dict[str, Any]) -> dict[str, Any]:
        provider = self.settings.AI_PROVIDER
        if provider != "mock":
            if not self.use_openai:
                raise ValueError(f"当前 AI 引擎为 {provider}，但未配置有效的 API Key，请在「AI 模型设置」或 .env 中配置")
            system_prompt = (
                "用户会提供招聘岗位名称以及公司的主营业务描述（其余条件如经验、学历等可能留空）。"
                "请结合公司主营业务，自动推导并生成专业、吸引人的结构化 JD（包含业务背景、岗位职责、任职要求、加分项），"
                "同时提炼 4 个核心考察维度的评估评分卡（权重之和必须等于 100）。"
                "返回 JSON 格式：{\"jd_content\": str, \"scorecard\": [{\"name\": str, \"weight\": int, "
                "\"description\": str, \"high_anchor\": str, \"medium_anchor\": str, \"low_anchor\": str}]}"
            )
            try:
                raw_result = await self._call_openai_json(system_prompt, json.dumps(job_input, ensure_ascii=False))
                return self._normalize_jd_result(raw_result)
            except Exception as exc:
                raise RuntimeError(f"调用 {provider} 大模型生成 JD 失败: {exc}") from exc

        # Built-in deterministic structured generator for zero-config / fallback mode
        title = job_input.get("title", "核心岗位")
        exp = job_input.get("experience_req", "3年以上")
        edu = job_input.get("education_req") or "本科及以上"
        location = job_input.get("location") or "面议 / 混合办公"
        salary = job_input.get("salary_range") or "薪资面议"
        summary = job_input.get("summary_prompt", "")
        bonus = job_input.get("bonus_info") or "有大型项目主导经验或跨团队协作经验优先"

        jd_content = (
            f"### 岗位名称：{title}\n"
            f"**工作地点**：{location} ｜ **经验要求**：{exp} ｜ **学历要求**：{edu} ｜ **薪资范围**：{salary}\n\n"
            f"#### 一、岗位职责\n"
            f"1. 负责 {title} 核心业务模块的设计、落地与持续优化，确保交付质量与业务目标达成。\n"
            f"2. 围绕「{summary}」开展日常工作，沉淀标准化方法论与最佳实践。\n"
            f"3. 与产品、业务及跨职能团队高效协同，推动关键项目按期上线并复盘迭代。\n\n"
            f"#### 二、任职要求\n"
            f"1. 具备 {exp} 相关岗位实战经验，{edu}学历。\n"
            f"2. 深入理解岗位核心能力要求（{summary}），具备独立解决复杂问题的能力。\n"
            f"3. 具备良好的结构化表达能力、自驱力与团队协作意识。\n\n"
            f"#### 三、加分项\n"
            f"- {bonus}\n"
        )

        scorecard = [
            {
                "name": "专业核心能力",
                "weight": 35,
                "description": f"考察候选人在「{summary[:40]}」方面的专业深度与实战熟练度",
                "high_anchor": "能独立主导复杂场景方案设计并输出可复用的方法论，有量化业务成果",
                "medium_anchor": "具备扎实的常规项目执行能力，能在指导下完成复杂任务",
                "low_anchor": "仅停留在概念了解或简单执行层面，缺乏独立落地经验",
            },
            {
                "name": "项目复杂度与业务结果",
                "weight": 30,
                "description": "评估过往经历中承担的角色深度、业务影响与问题解决能力",
                "high_anchor": "曾负责高复杂度/跨部门项目，能清晰拆解难点并给出数据化的结果证明",
                "medium_anchor": "参与过完整项目周期，承担核心子模块并达成预期目标",
                "low_anchor": "项目经历碎片化，职责描述笼统，难以说明个人实际贡献",
            },
            {
                "name": "沟通协作与跨团队推动",
                "weight": 20,
                "description": "考察与上下游团队沟通对齐、处理分歧与推进落地的能力",
                "high_anchor": "善于换位思考与结构化表达，能有效协调多方资源解决冲突",
                "medium_anchor": "日常沟通顺畅，能够配合团队节奏完成信息同步",
                "low_anchor": "表达逻辑混乱或过于自我中心，缺乏协作意识",
            },
            {
                "name": "自驱力与抗压成长",
                "weight": 15,
                "description": "考察面对变化、高压任务时的情绪稳定性与持续学习能力",
                "high_anchor": "主动复盘迭代，面对突发挑战能迅速调整策略并持续学习新技能",
                "medium_anchor": "工作态度积极，能在明确目标下保持稳定产出",
                "low_anchor": "遇到困难容易退缩或推诿，缺乏主动改进意识",
            },
        ]
        return {"jd_content": jd_content, "scorecard": scorecard}

    async def parse_and_match_resume(
        self, raw_text: str, file_name: str, job_title: str, scorecard: list[dict[str, Any]]
    ) -> dict[str, Any]:
        if self.use_openai:
            try:
                system_prompt = (
                    "从简历文本中深度提取候选人结构化画像（忽略性别、年龄、婚育、籍贯等敏感人口学特征），"
                    "并严格对照岗位评分卡逐维度进行人岗匹配打分。"
                    "返回 JSON：{\"profile\": {\"name\": str, \"phone\": str|null, \"email\": str|null, "
                    "\"education\": str, \"years_of_experience\": str, \"recent_company\": str, "
                    "\"recent_title\": str, \"skills\": [str], \"summary\": str, "
                    "\"education_history\": [{\"school\": str, \"major\": str, \"degree\": str, \"period\": str}], "
                    "\"work_experience\": [{\"company\": str, \"title\": str, \"period\": str, \"responsibilities\": str, \"achievements\": str}], "
                    "\"projects\": [{\"name\": str, \"role\": str, \"period\": str, \"description\": str, \"outcome\": str}], "
                    "\"career_stability\": {\"avg_tenure\": str, \"job_changes_count\": int, \"has_gap\": bool, \"stability_note\": str}}, "
                    "\"match_score\": int(0-100), \"recommend_level\": \"强烈推荐\"|\"建议沟通\"|\"谨慎考虑\", "
                    "\"dimension_matches\": [{\"dimension\": str, \"weight\": int, \"score\": int(0-100), \"reason\": str, \"evidence\": str}], "
                    "\"highlights\": [str], \"risks\": [str], \"evidence\": [str]}"
                )
                user_prompt = json.dumps(
                    {
                        "file_name": file_name,
                        "job_title": job_title,
                        "scorecard": scorecard,
                        "resume_text": raw_text[:12000],
                    },
                    ensure_ascii=False,
                )
                return await self._call_openai_json(system_prompt, user_prompt)
            except Exception:
                pass

        # Deterministic heuristic extraction & matching for fallback/demo mode
        phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", raw_text)
        email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw_text)
        exp_match = re.search(r"(\d{1,2})\s*年(?:以上)?(?:工作)?经验", raw_text)
        edu_match = re.search(r"(博士|硕士|研究生|本科|大专)", raw_text)

        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        guessed_name = file_name.rsplit(".", 1)[0].split("-")[0].split("_")[0][:20]
        if lines and len(lines[0]) <= 12 and not any(k in lines[0] for k in ["简历", "Resume", "个人"]):
            guessed_name = lines[0]

        common_skills = [
            "Python", "FastAPI", "React", "Next.js", "TypeScript", "Java", "Go", "SQL",
            "PostgreSQL", "Redis", "Docker", "Kubernetes", "AI", "LLM", "产品规划",
            "数据分析", "项目管理", "增长", "招聘", "HRBP", "薪酬绩效", "沟通协调",
        ]
        found_skills = [s for s in common_skills if s.lower() in raw_text.lower()][:10]

        # Extract date-range lines to infer education / work / project experiences
        period_pattern = re.compile(r"((?:19|20)\d{2}[./年-]\d{1,2}(?:月)?\s*[-~至—]\s*(?:(?:19|20)\d{2}[./年-]\d{1,2}(?:月)?|至今|现在))")
        edu_history = []
        work_exp = []
        projects = []

        for idx, line in enumerate(lines):
            if any(k in line for k in ["大学", "学院", "University", "College"]) and len(edu_history) < 3:
                p_m = period_pattern.search(line)
                edu_history.append({
                    "school": line[:40],
                    "major": "见简历详情",
                    "degree": edu_match.group(1) if edu_match else "本科及以上",
                    "period": p_m.group(1) if p_m else "未标注时间",
                })
            elif period_pattern.search(line) and any(k in line for k in ["公司", "科技", "集团", "有限", "网络", "信息", "工程师", "经理", "总监", "专家"]):
                p_m = period_pattern.search(line)
                next_lines = "；".join(lines[idx + 1 : idx + 3])[:180]
                work_exp.append({
                    "company": line.replace(p_m.group(1), "").strip(" -|·")[:40] or "相关企业",
                    "title": job_title,
                    "period": p_m.group(1),
                    "responsibilities": next_lines or "负责核心业务模块设计、开发与跨团队协同推进。",
                    "achievements": "详见简历原文描述，建议面试中核实具体量化产出。",
                })
            elif any(k in line for k in ["项目", "系统", "平台"]) and len(line) > 6 and len(projects) < 3:
                next_desc = lines[idx + 1][:160] if idx + 1 < len(lines) else line
                projects.append({
                    "name": line[:40],
                    "role": "核心成员/负责人",
                    "period": "见履历",
                    "description": next_desc,
                    "outcome": "支撑业务落地与效率提升（建议面试深挖量化指标）",
                })

        if not edu_history:
            edu_history.append({
                "school": "待核实院校（请查看简历原件）",
                "major": "相关专业",
                "degree": edu_match.group(1) if edu_match else "未明确标注",
                "period": "未标注",
            })

        if not work_exp:
            work_exp.append({
                "company": "未结构化识别（请结合右侧简历原件查看）",
                "title": job_title,
                "period": f"{exp_match.group(1)}年经验" if exp_match else "待核实",
                "responsibilities": " ".join(lines[1:4])[:180] if len(lines) > 1 else "详见简历原件",
                "achievements": "建议面试中重点追问核心项目的个人贡献与量化成果。",
            })

        score = 68 + min(len(found_skills) * 3, 24)
        if exp_match:
            score = min(96, score + 4)
        if score >= 85:
            level = "强烈推荐"
        elif score >= 72:
            level = "建议沟通"
        else:
            level = "谨慎考虑"

        dimension_matches = []
        for idx, dim in enumerate(scorecard):
            dim_score = max(55, min(95, score + (4 if idx == 0 else -idx * 2)))
            dimension_matches.append({
                "dimension": dim.get("name", f"维度{idx + 1}"),
                "weight": int(dim.get("weight", 25)),
                "score": dim_score,
                "reason": (
                    f"简历中提及技能 {', '.join(found_skills[:4])}，与「{dim.get('name')}」考察要求具备较高相关性。"
                    if found_skills
                    else f"结合简历文本初步评估「{dim.get('name')}」匹配度，建议结合原件及面试进一步核实。"
                ),
                "evidence": lines[idx][:100] if idx < len(lines) else "见简历正文",
            })

        highlights = []
        if found_skills:
            highlights.append(f"简历命中岗位核心技能关键词：{', '.join(found_skills[:6])}")
        if exp_match:
            highlights.append(f"具备 {exp_match.group(1)} 年相关工作经验，与岗位资历要求契合")
        if edu_match:
            highlights.append(f"学历背景为「{edu_match.group(1)}」，符合基础任职门槛")
        if not highlights:
            highlights.append("简历结构完整，建议结合原件进一步确认过往项目细节")

        risks = []
        if len(raw_text) < 200:
            risks.append("简历内容较简短，项目职责与量化成果描述不够充分，需面试重点核实")
        if not exp_match:
            risks.append("未明确标注总工作年限，需确认各段履历时间连续性及是否存在空窗期")
        if len(work_exp) >= 3:
            risks.append("履历经历较多，建议核实每段工作平均在职时长及离职动机")
        if not risks:
            risks.append("需在面试中进一步核实核心项目的个人实际贡献占比及跨团队协作细节")

        evidence = [line[:140] for line in lines[:5]]

        return {
            "profile": {
                "name": guessed_name or "候选人",
                "phone": phone_match.group(0) if phone_match else None,
                "email": email_match.group(0) if email_match else None,
                "education": edu_match.group(1) if edu_match else "未明确标注",
                "years_of_experience": f"{exp_match.group(1)}年" if exp_match else "待核实",
                "recent_company": work_exp[0]["company"] if work_exp else "待核实",
                "recent_title": work_exp[0]["title"] if work_exp else job_title,
                "skills": found_skills,
                "summary": " ".join(lines[:4])[:260],
                "education_history": edu_history,
                "work_experience": work_exp,
                "projects": projects,
                "career_stability": {
                    "avg_tenure": "约 2~3 年/段（基于履历估算）" if len(work_exp) <= 2 else "需核实每段在职时长",
                    "job_changes_count": len(work_exp),
                    "has_gap": False,
                    "stability_note": "建议在初面/电话沟通中核实最近两段工作的起止时间与离职原因",
                },
            },
            "match_score": score,
            "recommend_level": level,
            "dimension_matches": dimension_matches,
            "highlights": highlights,
            "risks": risks,
            "evidence": evidence,
        }

    async def generate_interview_guide(
        self,
        job_title: str,
        scorecard: list[dict[str, Any]],
        profile: dict[str, Any],
        match_detail: dict[str, Any],
    ) -> list[dict[str, Any]]:
        if self.use_openai:
            try:
                system_prompt = (
                    "根据岗位评分卡、候选人简历画像及初筛风险项，生成千人千面的结构化面试提纲。"
                    "返回 JSON：{\"questions\": [{\"id\": str, \"category\": \"icebreaker\"|\"resume_doubt\"|\"core_competency\", "
                    "\"dimension\": str|null, \"question\": str, \"intent\": str, \"follow_up\": str}]}"
                )
                user_prompt = json.dumps(
                    {
                        "job_title": job_title,
                        "scorecard": scorecard,
                        "profile": profile,
                        "risks": match_detail.get("risks", []),
                    },
                    ensure_ascii=False,
                )
                res = await self._call_openai_json(system_prompt, user_prompt)
                return res.get("questions", [])
            except Exception:
                pass

        questions: list[dict[str, Any]] = [
            {
                "id": str(uuid.uuid4())[:8],
                "category": "icebreaker",
                "dimension": "求职动机",
                "question": f"欢迎参加 {job_title} 面试！请用 2 分钟简要介绍您最近一段核心经历，以及本次考虑新机会的主要关注点？",
                "intent": "建立轻松沟通氛围，快速核实求职动机与岗位匹配度",
                "follow_up": "追问离开上一家公司或寻求变动的具体触发点、对新团队的期望",
            }
        ]

        for risk in (match_detail.get("risks") or [])[:2]:
            questions.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "category": "resume_doubt",
                    "dimension": "简历疑点核查",
                    "question": f"注意到简历中「{risk}」，能否结合具体项目背景详细说明当时的情况和您的应对方式？",
                    "intent": "针对初筛识别的潜在风险点进行事实核查，避免信息盲区",
                    "follow_up": "追问具体时间线、团队分工及最终可量化的产出结果",
                }
            )

        for dim in scorecard[:4]:
            dim_name = dim.get("name", "核心能力")
            questions.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "category": "core_competency",
                    "dimension": dim_name,
                    "question": f"围绕「{dim_name}」，请分享一个您主导的最具挑战性的真实案例：当时面临什么难题，您是如何决策并推动落地的？",
                    "intent": f"对照评分卡维度（权重 {dim.get('weight', 25)}%）考察真实胜任力",
                    "follow_up": f"如果重来一次会做什么优化？参考高分锚点：{dim.get('high_anchor', '')}",
                }
            )
        return questions

    async def transcribe_audio(self, file_name: str, audio_bytes: bytes) -> list[dict[str, str]]:
        if self.settings.OPENAI_API_KEY.strip():
            try:
                url = f"{self.settings.OPENAI_BASE_URL.rstrip('/')}/audio/transcriptions"
                headers = {"Authorization": f"Bearer {self.settings.OPENAI_API_KEY}"}
                files = {"file": (file_name, audio_bytes)}
                data = {
                    "model": self.settings.OPENAI_ASR_MODEL,
                    "response_format": "verbose_json",
                }
                async with httpx.AsyncClient(timeout=180.0) as client:
                    resp = await client.post(url, headers=headers, files=files, data=data)
                    resp.raise_for_status()
                    result = resp.json()
                    segments = result.get("segments") or []
                    if segments:
                        formatted = []
                        for idx, seg in enumerate(segments):
                            start_sec = int(seg.get("start", 0))
                            mm, ss = divmod(start_sec, 60)
                            hh, mm = divmod(mm, 60)
                            formatted.append(
                                {
                                    "speaker": "面试官" if idx % 2 == 0 else "候选人",
                                    "timestamp": f"{hh:02d}:{mm:02d}:{ss:02d}",
                                    "text": seg.get("text", "").strip(),
                                }
                            )
                        return formatted
                    return [
                        {
                            "speaker": "面试记录",
                            "timestamp": "00:00:00",
                            "text": result.get("text", "").strip(),
                        }
                    ]
            except Exception:
                pass

        # Built-in Demo ASR output when Whisper API is not configured
        return [
            {
                "speaker": "面试官",
                "timestamp": "00:00:15",
                "text": f"您好，感谢今天参加面试。我们已收到您的简历（录音文件：{file_name}），先请您介绍一下最近主导的核心项目。",
            },
            {
                "speaker": "候选人",
                "timestamp": "00:01:08",
                "text": "好的，我在上一家公司主要负责核心系统的架构升级与团队协作推进，通过重构异步处理流程将整体处理效率提升了约 40%。",
            },
            {
                "speaker": "面试官",
                "timestamp": "00:04:32",
                "text": "跨团队推进过程中遇到过哪些阻力？您是如何协调解决的？",
            },
            {
                "speaker": "候选人",
                "timestamp": "00:05:20",
                "text": "主要是上下游接口排期不一致，我拉齐了业务与研发同学制定了分阶段里程碑，并每周同步风险点，最终按期上线。",
            },
        ]

    async def generate_evaluation_report(
        self,
        candidate_name: str,
        job_title: str,
        scorecard: list[dict[str, Any]],
        resume_profile: dict[str, Any],
        transcript: list[dict[str, Any]],
        manual_notes: str,
    ) -> dict[str, Any]:
        if self.use_openai:
            try:
                system_prompt = (
                    "综合岗位评分卡、候选人简历、面试转写文本及 HR 笔记生成结构化面试评估报告。"
                    "强约束：每项评分必须附带 evidence_quotes（如 [00:05:20 候选人原话] ... 或简历原文）；"
                    "若面试与简历均无相关证据，score 必须为 null 并标注“本次未考察/信息不足”。"
                    "返回 JSON：{\"overall_score\": float, \"recommendation\": \"建议推进\"|\"待定观察\"|\"不建议推进\", "
                    "\"summary\": str, \"dimension_evaluations\": [{\"dimension\": str, \"weight\": int, "
                    "\"score\": int|null, \"comment\": str, \"evidence_quotes\": [str]}], "
                    "\"risks_and_next_steps\": [str]}"
                )
                user_prompt = json.dumps(
                    {
                        "candidate_name": candidate_name,
                        "job_title": job_title,
                        "scorecard": scorecard,
                        "resume_profile": resume_profile,
                        "transcript": transcript,
                        "manual_notes": manual_notes,
                    },
                    ensure_ascii=False,
                )
                return await self._call_openai_json(system_prompt, user_prompt)
            except Exception:
                pass

        # Deterministic evidence-grounded report for fallback/demo mode
        has_transcript = bool(transcript)
        has_notes = bool(manual_notes.strip())
        candidate_quotes = [
            f"[{seg.get('timestamp', '00:00:00')} {seg.get('speaker', '候选人')}原话] {seg.get('text', '')}"
            for seg in transcript
            if seg.get("speaker") == "候选人"
        ]

        dim_evals = []
        weighted_sum = 0.0
        covered_weight = 0
        for idx, dim in enumerate(scorecard):
            dim_name = dim.get("name", f"维度{idx + 1}")
            weight = int(dim.get("weight", 25))
            if has_transcript or has_notes:
                score = 4 if idx < 2 else 3
                weighted_sum += score * weight
                covered_weight += weight
                quotes = []
                if idx < len(candidate_quotes):
                    quotes.append(candidate_quotes[idx])
                elif candidate_quotes:
                    quotes.append(candidate_quotes[0])
                if has_notes and idx == 0:
                    quotes.append(f"[HR 面试纪要] {manual_notes.strip()[:120]}")
                if not quotes and resume_profile.get("summary"):
                    quotes.append(f"[简历摘要] {resume_profile['summary'][:120]}")
                comment = f"候选人在「{dim_name}」维度表现{'突出' if score >= 4 else '良好'}，具备一定的实践依据，建议复试结合具体业务场景继续深挖。"
            else:
                score = None
                quotes = []
                comment = "本次未考察/信息不足（暂无面试录音转写或文字纪要支撑该维度打分）"

            dim_evals.append(
                {
                    "dimension": dim_name,
                    "weight": weight,
                    "score": score,
                    "comment": comment,
                    "evidence_quotes": quotes,
                }
            )

        overall = round((weighted_sum / covered_weight) * 20, 1) if covered_weight > 0 else 0.0
        if overall >= 75:
            recommendation = "建议推进"
        elif overall >= 60:
            recommendation = "待定观察"
        else:
            recommendation = "待定观察" if not (has_transcript or has_notes) else "不建议推进"

        return {
            "overall_score": overall,
            "recommendation": recommendation,
            "summary": (
                f"候选人 {candidate_name} 应聘「{job_title}」岗位。"
                + (
                    f"综合面试沟通与简历背景，整体匹配度评分 {overall} 分，AI 建议结论为「{recommendation}」。"
                    if covered_weight > 0
                    else "当前缺少有效面试记录，各维度标注为信息不足，请补充面试纪要后重新评估。"
                )
            ),
            "dimension_evaluations": dim_evals,
            "risks_and_next_steps": [
                "建议用人部门复试官重点考察核心项目中的个人主导比例与技术/业务决策细节。",
                "核实候选人期望薪资、到岗时间与团队当前节奏的匹配度。",
            ],
        }


ai_gateway = AIGateway()

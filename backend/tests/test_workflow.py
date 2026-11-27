import time
import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_end_to_end_hr_workflow(client: TestClient):
    # 1. Create Job + AI JD & Scorecard
    res = client.post(
        "/api/v1/jobs",
        json={
            "title": "高级后端工程师 (Python/AI)",
            "department": "技术研发部",
            "experience_req": "5年以上",
            "education_req": "本科及以上",
            "salary_range": "30k-50k",
            "location": "上海",
            "summary_prompt": "负责高并发 FastAPI 服务架构与大模型工程化落地",
            "bonus_info": "有招聘或 HR SaaS 经验优先",
            "auto_generate": True,
        },
    )
    assert res.status_code == 200
    job = res.json()
    job_id = job["id"]
    assert len(job["scorecard_json"]) == 4
    assert sum(d["weight"] for d in job["scorecard_json"]) == 100

    # Activate job
    act = client.patch(f"/api/v1/jobs/{job_id}", json={"status": "active"})
    assert act.status_code == 200
    assert act.json()["status"] == "active"

    # 2. Batch upload resumes (txt sample)
    sample_resume = (
        "张三\n"
        "手机：13800138000\n"
        "邮箱：zhangsan@example.com\n"
        "学历：硕士\n"
        "6年工作经验，熟练掌握 Python, FastAPI, PostgreSQL, Redis, Docker 与 AI LLM 工程化。\n"
    ).encode("utf-8")

    upload_res = client.post(
        f"/api/v1/jobs/{job_id}/resumes/batch",
        files=[("files", ("张三-高级后端.txt", sample_resume, "text/plain"))],
    )
    assert upload_res.status_code == 200
    batch_data = upload_res.json()
    batch_id = batch_data["batch_id"]
    cand_id = batch_data["items"][0]["candidate_id"]

    # Poll batch status briefly until async local task finishes
    for _ in range(20):
        b_status = client.get(f"/api/v1/batches/{batch_id}/status").json()
        if b_status["status"] == "completed":
            break
        time.sleep(0.1)

    cand = client.get(f"/api/v1/candidates/{cand_id}").json()
    # Human-in-the-loop invariant: AI parsed resume, but status MUST remain pending_screen
    assert cand["status"] == "pending_screen"
    assert cand["latest_resume"]["parse_status"] == "success"
    assert cand["latest_resume"]["ai_match_score"] >= 70
    assert cand["masked_phone"] == "138****8000"
    assert len(cand["latest_resume"]["ai_match_detail_json"]["dimension_matches"]) == 4
    assert "work_experience" in cand["latest_resume"]["parsed_profile_json"]

    # Original resume file preview endpoint
    resume_id = cand["latest_resume"]["id"]
    file_res = client.get(f"/api/v1/resumes/{resume_id}/file")
    assert file_res.status_code == 200
    assert "张三" in file_res.text

    # 3. AI operator cannot change status
    forbid = client.patch(
        f"/api/v1/candidates/{cand_id}/status",
        headers={"X-HR-Operator": "ai-worker"},
        json={"target_status": "rejected"},
    )
    assert forbid.status_code == 403

    # HR approves to interview
    ok = client.patch(
        f"/api/v1/candidates/{cand_id}/status",
        headers={"X-HR-Operator": "hr-lisa"},
        json={"target_status": "to_interview"},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "to_interview"

    # 4. Generate interview guide
    guide_res = client.post(f"/api/v1/candidates/{cand_id}/interview-guide/generate")
    assert guide_res.status_code == 200
    assert len(guide_res.json()["questions_json"]) >= 3

    # 5. Create interview record (manual notes)
    rec_res = client.post(
        f"/api/v1/candidates/{cand_id}/interview-records",
        data={"manual_notes": "候选人对 FastAPI 异步任务队列和 LLM JSON Schema 约束有深入实战经验。"},
    )
    assert rec_res.status_code == 200

    # 6. Generate evaluation report
    rep_res = client.post(f"/api/v1/candidates/{cand_id}/evaluation-reports")
    assert rep_res.status_code == 200
    report = rep_res.json()
    assert report["is_human_reviewed"] is False

    # HR reviews & edits report
    final_content = dict(report["final_content_json"])
    final_content["overall_score"] = 88.0
    rev_res = client.put(
        f"/api/v1/candidates/{cand_id}/evaluation-report",
        json={"final_content_json": final_content, "hr_final_comment": "建议推进业务复试"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["is_human_reviewed"] is True

    # 7. Export Markdown / DOCX / PDF
    md_res = client.get(f"/api/v1/candidates/{cand_id}/evaluation-report/export?format=md")
    assert md_res.status_code == 200
    assert "张三" in md_res.json()["content"]

    docx_res = client.get(f"/api/v1/candidates/{cand_id}/evaluation-report/export?format=docx")
    assert docx_res.status_code == 200
    assert len(docx_res.content) > 500

    pdf_res = client.get(f"/api/v1/candidates/{cand_id}/evaluation-report/export?format=pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # 8. Privacy purge
    del_res = client.delete(f"/api/v1/candidates/{cand_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/candidates/{cand_id}").status_code == 404

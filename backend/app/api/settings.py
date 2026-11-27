import os
from pathlib import Path
from typing import Literal, Optional
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.config import ENV_FILE, get_settings

router = APIRouter(prefix="/settings", tags=["AI Settings"])


class AISettingsResponse(BaseModel):
    ai_provider: str
    deepseek_model: str
    deepseek_base_url: str
    has_deepseek_key: bool
    masked_deepseek_key: str
    openai_model: str
    openai_base_url: str
    has_openai_key: bool


class AISettingsUpdateRequest(BaseModel):
    ai_provider: Literal["mock", "deepseek", "openai"]
    deepseek_api_key: Optional[str] = None
    deepseek_base_url: Optional[str] = None
    deepseek_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_model: Optional[str] = None


def _mask_key(key: str) -> str:
    k = key.strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "****"
    return f"{k[:4]}****{k[-4:]}"


def _persist_env_vars(updates: dict[str, str]) -> None:
    env_path = Path(".env") if Path(".env").exists() else ENV_FILE
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    existing_keys: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            new_lines.append(line)
            continue
        k, _ = stripped.split("=", 1)
        k = k.strip()
        if k in updates:
            new_lines.append(f"{k}={updates[k]}")
            existing_keys.add(k)
        else:
            new_lines.append(line)

    for k, v in updates.items():
        if k not in existing_keys:
            new_lines.append(f"{k}={v}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@router.get("/ai", response_model=AISettingsResponse)
async def get_ai_settings():
    s = get_settings()
    return AISettingsResponse(
        ai_provider=s.AI_PROVIDER,
        deepseek_model=s.DEEPSEEK_MODEL,
        deepseek_base_url=s.DEEPSEEK_BASE_URL,
        has_deepseek_key=bool(s.DEEPSEEK_API_KEY.strip()),
        masked_deepseek_key=_mask_key(s.DEEPSEEK_API_KEY),
        openai_model=s.OPENAI_MODEL,
        openai_base_url=s.OPENAI_BASE_URL,
        has_openai_key=bool(s.OPENAI_API_KEY.strip()),
    )


@router.put("/ai", response_model=AISettingsResponse)
async def update_ai_settings(payload: AISettingsUpdateRequest):
    updates: dict[str, str] = {"AI_PROVIDER": payload.ai_provider}

    if payload.deepseek_api_key is not None and payload.deepseek_api_key.strip():
        updates["DEEPSEEK_API_KEY"] = payload.deepseek_api_key.strip()
    if payload.deepseek_base_url is not None:
        updates["DEEPSEEK_BASE_URL"] = payload.deepseek_base_url.strip()
    if payload.deepseek_model is not None:
        updates["DEEPSEEK_MODEL"] = payload.deepseek_model.strip()

    if payload.openai_api_key is not None and payload.openai_api_key.strip():
        updates["OPENAI_API_KEY"] = payload.openai_api_key.strip()
    if payload.openai_base_url is not None:
        updates["OPENAI_BASE_URL"] = payload.openai_base_url.strip()
    if payload.openai_model is not None:
        updates["OPENAI_MODEL"] = payload.openai_model.strip()

    for k, v in updates.items():
        os.environ[k] = v

    _persist_env_vars(updates)
    get_settings.cache_clear()
    return await get_ai_settings()


@router.post("/ai/test")
async def test_ai_connection():
    s = get_settings()
    if s.AI_PROVIDER == "mock":
        return {"ok": True, "provider": "mock", "message": "当前为内置演示引擎，无需外部 API Key。"}

    if s.AI_PROVIDER == "deepseek":
        api_key = s.DEEPSEEK_API_KEY.strip()
        base_url = s.DEEPSEEK_BASE_URL.strip()
        model = s.DEEPSEEK_MODEL.strip()
    else:
        api_key = s.OPENAI_API_KEY.strip()
        base_url = s.OPENAI_BASE_URL.strip()
        model = s.OPENAI_MODEL.strip()

    if not api_key:
        raise HTTPException(status_code=400, detail=f"请先填写 {s.AI_PROVIDER.upper()} API Key")

    url = f"{base_url.rstrip('/')}/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "max_tokens": 16,
                    "messages": [{"role": "user", "content": "请回复 OK"}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            reply = data["choices"][0]["message"]["content"]
            return {"ok": True, "provider": s.AI_PROVIDER, "model": model, "reply": reply}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"连接测试失败: {exc}")

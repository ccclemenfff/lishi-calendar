"""Browser-specific model connections for the local Flask service."""
import json
from dataclasses import dataclass, field
from secrets import token_urlsafe
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import jsonify, request

from agent import DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, model_config


# Presets use the providers' Chat Completions endpoints. Accounts with a newer
# model or a dedicated deployment can supply its exact model ID in the form.
PROVIDERS = {
    "deepseek": ("DeepSeek", DEEPSEEK_BASE_URL, [DEEPSEEK_MODEL, "deepseek-pro"]),
    "openai": ("OpenAI", "https://api.openai.com/v1", ["gpt-5-mini", "gpt-4.1", "gpt-4o-mini"]),
    "anthropic": ("Anthropic · Claude", "https://api.anthropic.com/v1", ["claude-sonnet-5", "claude-sonnet-4-6", "claude-haiku-4-5"]),
    "google": ("Google · Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", ["gemini-3.8-flash", "gemini-3.8-flash-lite"]),
    "qwen": ("阿里云 · 通义千问", "https://dashscope.aliyuncs.com/compatible-mode/v1", ["qwen-plus", "qwen-flash", "qwen-max"]),
    "moonshot": ("月之暗面 · Kimi", "https://api.moonshot.cn/v1", ["kimi-k2.5", "kimi-k2-0905-preview"]),
    "zhipu": ("智谱 · GLM", "https://open.bigmodel.cn/api/paas/v4", ["glm-4.7", "glm-4.5-air"]),
    "doubao": ("火山方舟 · 豆包", "https://ark.cn-beijing.volces.com/api/v3", ["doubao-seed-1-8-251228"]),
    "baidu": ("百度千帆 · 文心", "https://qianfan.baidubce.com/v2", ["ernie-4.5-turbo-128k"]),
    "minimax": ("MiniMax", "https://api.minimax.cn/v1", ["MiniMax-M3.1", "MiniMax-M3"]),
    "hunyuan": ("腾讯 · 混元 TokenHub", "https://tokenhub.tencentmaas.com/v1", ["hy4", "hy3"]),
    "mistral": ("Mistral AI", "https://api.mistral.ai/v1", ["mistral-large-latest", "mistral-small-latest"]),
    "xai": ("xAI · Grok", "https://api.x.ai/v1", ["grok-4-1-fast-non-reasoning", "grok-4-1-fast-reasoning"]),
}
COOKIE = "lishi_model_session"


@dataclass(frozen=True)
class Selection:
    provider: str
    model: str
    key: str = field(repr=False)
    workspace: str = ""

    @property
    def connection(self):
        return PROVIDERS[self.provider][1], self.model, self.key


def checked_key(value, provider, previous):
    if not isinstance(value, str):
        raise ValueError("API Key 须为文本。")
    key = value.strip() or (previous.key if previous and previous.provider == provider else "")
    if not key or len(key) > 4096 or not all("!" <= c <= "~" for c in key):
        raise ValueError("请粘贴所选厂商的有效 API Key。")
    return key


def workspace_id(provider, value):
    if not isinstance(value, str):
        raise ValueError("工作区 ID 须为文本。")
    value = value.strip()
    if value and (provider != "anthropic" or len(value) > 200 or not all(c.isascii() and (c.isalnum() or c in "_-") for c in value)):
        raise ValueError("工作区 ID 格式有误。")
    return value


def provider_models(provider, key, workspace):
    headers = {"Authorization": "Bearer " + key}
    if provider == "anthropic":
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        if workspace:
            headers["anthropic-workspace-id"] = workspace
    req = Request(PROVIDERS[provider][1] + "/models", headers=headers)
    try:
        with urlopen(req, timeout=12) as res:
            rows = json.load(res)["data"]
        models = sorted({row["id"] for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)})
    except HTTPError as err:
        raise ValueError(f"厂商读取模型列表时返回 HTTP {err.code}。可核对密钥，或直接填写模型 ID。") from err
    except (OSError, URLError, ValueError, TypeError, KeyError) as err:
        raise ValueError("未读取到厂商模型列表，可直接填写模型 ID。") from err
    if not models:
        raise ValueError("厂商未返回模型列表，可直接填写模型 ID。")
    return models


def register_model_settings(app):
    # The browser holds an opaque session cookie. Secrets live only in this
    # process and are never placed in Flask's client-side session or SQLite.
    selections = {}
    lock = Lock()

    def current():
        with lock:
            return selections.get(request.cookies.get(COOKIE))

    @app.post("/api/model-settings/models")
    def list_models():
        data = request.get_json()
        if not isinstance(data, dict):
            raise ValueError("请选择厂商。")
        provider = data.get("provider")
        if not isinstance(provider, str) or provider not in PROVIDERS:
            raise ValueError("请选择列表中的厂商。")
        key = checked_key(data.get("api_key", ""), provider, current())
        workspace = workspace_id(provider, data.get("workspace", ""))
        return jsonify(models=provider_models(provider, key, workspace))

    @app.route("/api/model-settings", methods=["GET", "PUT", "DELETE"])
    def settings():
        token = request.cookies.get(COOKIE)
        if request.method == "DELETE":
            with lock:
                selections.pop(token, None)
            response = jsonify(saved=False)
            response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="Strict")
        elif request.method == "PUT":
            data = request.get_json()
            if not isinstance(data, dict):
                raise ValueError("请填写厂商、模型和 API Key。")
            provider = data.get("provider")
            if not isinstance(provider, str) or provider not in PROVIDERS:
                raise ValueError("请选择列表中的厂商。")
            model, key, workspace = (data.get(k, "") for k in ("model", "api_key", "workspace"))
            if not all(isinstance(v, str) for v in (model, key, workspace)):
                raise ValueError("模型 ID、API Key 和工作区 ID 须为文本。")
            model, key, workspace = model.strip(), key.strip(), workspace.strip()
            if not model or len(model) > 200 or any(c.isspace() or not c.isprintable() for c in model):
                raise ValueError("请输入服务商提供的模型 ID。")
            workspace = workspace_id(provider, workspace)
            with lock:
                previous = selections.get(token)
                key = checked_key(key, provider, previous)
                if not previous:
                    token = token_urlsafe(32)
                selections[token] = Selection(provider, model, key, workspace)
            response = jsonify(saved=True, provider=provider, model=model)
            response.set_cookie(COOKIE, token, path="/api", httponly=True, samesite="Strict", secure=request.is_secure)
        else:
            choice = current()
            base, default_model, default_key = model_config()
            default_provider = next((p for p, (_, url, _) in PROVIDERS.items() if url == base.rstrip("/")), None)
            response = jsonify(
                providers=[dict(id=p, name=name, models=models) for p,(name,_,models) in PROVIDERS.items()],
                provider=choice.provider if choice else default_provider,
                model=choice.model if choice else default_model,
                workspace=choice.workspace if choice else "",
                saved=choice is not None, configured=bool(choice or default_key),
            )
        response.headers["Cache-Control"] = "no-store"
        return response

    return current


"""大模型调用统一封装（OpenAI 兼容协议）。

配置（环境变量，不要把真实 Key 写进代码或提交到仓库）：
- LLM_API_KEY：API Key；未设置时 generate() 直接返回 None，ai_service 降级规则模拟
- LLM_BASE_URL：兼容协议的服务地址，默认 https://api.openai.com/v1
  （通义千问、智谱、Kimi、DeepSeek 等均提供 OpenAI 兼容地址，换地址与模型即可）
- LLM_MODEL：模型名，默认 gpt-4o-mini
- LLM_TIMEOUT：单次调用超时秒数，默认 30

generate(prompt, schema) 约定：要求模型只返回 JSON 对象，解析成功返回 dict；
无 Key / 网络错误 / 超时 / 非 JSON / 非对象 一律返回 None，由调用方降级。
"""
import json
import os
import re
from typing import Optional

import httpx

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"


def _extract_json(text: str) -> Optional[dict]:
    """从模型输出中提取 JSON 对象：先整体解析，失败再截取首个 {...} 片段。"""
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None  # 解析出列表/字符串等非对象也视为不可用
    except Exception:
        pass
    # 整体解析失败的兜底：模型有时会在 JSON 前后夹带解释文字，截取第一个 { 到最后一个 } 再试一次
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


def generate(prompt: str, schema: Optional[dict] = None) -> Optional[dict]:
    """调用大模型并把回复解析为 JSON 字典；任何失败一律返回 None。

    这是 ai_service 双通道的“真实模型”一侧：返回 None 即触发调用方
    回退规则模拟（rule-mock），所以本函数不抛异常——无 Key、超时、
    网络错误、HTTP 非 200、响应结构异常、内容不是 JSON 对象，全部
    在这里收敛为 None。

    参数：
        prompt: 业务层拼好的用户提示词（已包含具体业务数据与返回要求）。
        schema: 可选，要返回的字段名集合（ai_service 传的是
            {字段名: ""} 字典）；只取其键名拼进 system 提示词，
            提醒模型必须包含这些字段，不做强类型校验（字段完整性
            由 ai_service._with_llm 再验一遍）。

    返回：解析出的 dict；失败时返回 None。
    """
    api_key = os.getenv("LLM_API_KEY")
    if not api_key:
        return None  # 未配置 Key 是最常见的降级触发条件：直接返回 None，不发请求
    base_url = os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    try:
        timeout = float(os.getenv("LLM_TIMEOUT", "30"))
    except ValueError:
        timeout = 30.0  # 环境变量写错成非数字时不报错，退回默认 30 秒
    schema_hint = ""
    if schema:
        # schema 提示拼装：只把字段名列进 system 提示词，约束模型返回的 JSON 结构
        keys = "、".join(schema.keys()) if isinstance(schema, dict) else str(schema)
        schema_hint = f"返回的 JSON 必须包含这些字段：{keys}。"
    # system 提示词定死“只返回 JSON 对象、不要代码块不要解释”，配合 _extract_json 解析
    messages = [
        {"role": "system", "content": "你是一个企业客户赋能平台的 AI 助手。只返回一个合法的 JSON 对象，不要输出 Markdown 代码块或任何解释文字。" + schema_hint},
        {"role": "user", "content": prompt},
    ]
    try:
        # OpenAI 兼容协议统一入口：换供应商只换 LLM_BASE_URL / LLM_MODEL 即可
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": messages, "temperature": 0.3},  # 低温度让结构化输出更稳定
            )
        if resp.status_code != 200:
            return None  # 鉴权失败/限流/服务异常等一律降级，不把错误抛给业务层
        data = resp.json()
        content = data["choices"][0]["message"]["content"]  # 兼容协议的标准回复路径
    except Exception:
        return None  # 超时、网络错误、响应结构不符合预期都收敛为 None
    return _extract_json(content)  # 内容仍可能不是纯 JSON，再经提取函数兜底解析

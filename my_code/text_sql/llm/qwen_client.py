import os
from typing import List, Dict, Any

from openai import OpenAI


client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


def qwen_chat_completion(messages: List[Dict[str, Any]], model: str = "qwen-plus") -> str:
    """
    一个简单的封装，返回模型生成的完整内容字符串。
    """
    completion = client.chat.completions.create(
        model=model,
        messages=messages,
    )
    return (completion.choices[0].message.content or "").strip()


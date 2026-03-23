import os

from langchain_openai import ChatOpenAI


def get_qwen_chat(model: str = "qwen-plus") -> ChatOpenAI:
    """
    使用 LangChain 的 ChatOpenAI 走 DashScope OpenAI-compatible 接口。
    """
    return ChatOpenAI(
        model=model,
        api_key=os.getenv("DASHSCOPE_API_KEY"),
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        temperature=0.0,
    )


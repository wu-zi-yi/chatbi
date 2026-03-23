import streamlit as st
import json
import os
from Langchain_chatbi_toolcall import ChatBI

# =========================================================
# 页面基本配置
# =========================================================
st.set_page_config(
    page_title="ChatBI 数据分析助手",
    page_icon="📊",
    layout="wide"
)

st.title("📊 ChatBI 数据分析助手")
st.caption("输入问题，自动生成SQL、查询数据、分析结果、生成图表")

# =========================================================
# 初始化 ChatBI（只初始化一次，不要每次提问都重新创建）
# =========================================================
@st.cache_resource
def get_chatbi():
    return ChatBI()

chatbi = get_chatbi()

# =========================================================
# 对话历史（存在 session_state 里，刷新前一直保留）
# =========================================================
if "history" not in st.session_state:
    st.session_state.history = []

# =========================================================
# 展示历史对话
# =========================================================
for msg in st.session_state.history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        # 如果有图表路径，把图表嵌入显示
        if msg.get("chart_path"):
            with open(msg["chart_path"], "r", encoding="utf-8") as f:
                st.components.v1.html(f.read(), height=650)

# =========================================================
# 用户输入框
# =========================================================
user_input = st.chat_input("请输入你的数据问题，例如：统计每天成型条码数量并画图")

if user_input:

    # 显示用户问题
    with st.chat_message("user"):
        st.markdown(user_input)
    st.session_state.history.append({"role": "user", "content": user_input})

    # 显示加载状态
    with st.chat_message("assistant"):
        with st.spinner("分析中，请稍候..."):
            result = chatbi.supervisor.run(user_input)

        # ── 展示 SQL ──────────────────────────────────────
        if result.get("sql"):
            st.markdown("**生成的 SQL：**")
            st.code(result["sql"], language="sql")

        # ── 展示数据 ──────────────────────────────────────
        if result.get("data"):
            st.markdown("**查询结果：**")
            try:
                import pandas as pd
                data_list = json.loads(result["data"])
                df = pd.DataFrame(data_list)
                st.dataframe(df, use_container_width=True)
            except:
                st.text(result["data"])

        # ── 展示分析结论 ───────────────────────────────────
        if result.get("summary"):
            st.markdown("**数据分析：**")
            st.info(result["summary"])

        # ── 展示图表 ──────────────────────────────────────
        chart_path = result.get("chart_path") or result.get("chart")
        if chart_path and isinstance(chart_path, str) and chart_path.endswith(".html"):
            st.markdown("**图表：**")
            with open(chart_path, "r", encoding="utf-8") as f:
                st.components.v1.html(f.read(), height=650)

        # ── 展示错误 ──────────────────────────────────────
        if result.get("error"):
            st.error(f"执行出错：{result['error']}")

        # 把本次回复存入历史
        reply = result.get("summary") or result.get("sql") or "已完成"
        st.session_state.history.append({
            "role":       "assistant",
            "content":    reply,
            "chart_path": chart_path if isinstance(chart_path, str) and chart_path.endswith(".html") else None
        })
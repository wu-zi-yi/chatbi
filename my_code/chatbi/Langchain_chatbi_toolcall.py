import os
import json
from typing import List, Dict, Any
from dataclasses import dataclass
import pymysql

from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate
from langchain_core.tools import tool


# ╔══════════════════════════════════════════════════════════╗
# ║                      LLM 初始化                          ║
# ╚══════════════════════════════════════════════════════════╝

llm = ChatOpenAI(
    model="qwen3.5-plus",
    openai_api_key=os.getenv("DASHSCOPE_API_KEY"),
    openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


# ╔══════════════════════════════════════════════════════════╗
# ║                      数据模块                            ║
# ║   负责和数据库交互：连接、查询、获取表结构              ║
# ╚══════════════════════════════════════════════════════════╝

@dataclass
class DorisConfig:
    host: str = "192.168.1.221"
    port: int = 9030
    user: str = "root"
    password: str = "1q!1q!"
    database: str = "llm_test"


class DorisClient:

    def __init__(self, cfg: DorisConfig):
        self.cfg = cfg

    def _connect(self):
        return pymysql.connect(
            host=self.cfg.host,
            port=self.cfg.port,
            user=self.cfg.user,
            password=self.cfg.password,
            database=self.cfg.database,
            cursorclass=pymysql.cursors.DictCursor,
        )

    def query(self, sql: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                data = cursor.fetchall()
        finally:
            conn.close()
        return list(data)

    # ⭐ 修改1：load_schema_text 同时获取表注释和字段注释
    def load_schema_text(self) -> str:

        # ⭐ 修改1a：新增查询表注释，从 information_schema.TABLES 获取
        table_comment_sql = """
        SELECT TABLE_NAME, TABLE_COMMENT
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = %s
        """
        # ⭐ 修改1b：字段查询新增 COLUMN_COMMENT
        column_sql = """
        SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, COLUMN_COMMENT
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME, ORDINAL_POSITION
        """

        conn = self._connect()
        try:
            with conn.cursor() as cursor:
                # 先查表注释，存成字典方便后面用
                cursor.execute(table_comment_sql, (self.cfg.database,))
                table_comment_rows = cursor.fetchall()

                # 再查字段信息
                cursor.execute(column_sql, (self.cfg.database,))
                col_rows = cursor.fetchall()
        finally:
            conn.close()

        # ⭐ 修改1c：把表注释存成 {表名: 注释} 的字典
        table_comments = {}
        for row in table_comment_rows:
            t = row["TABLE_NAME"]
            c = row.get("TABLE_COMMENT", "")
            if c:
                table_comments[t] = c

        # 整理字段信息
        tables = {}
        for row in col_rows:
            table   = row["TABLE_NAME"]
            col     = row["COLUMN_NAME"]
            dtype   = row.get("DATA_TYPE", "")
            comment = row.get("COLUMN_COMMENT", "")  # ⭐ 修改1d：读取字段注释

            # ⭐ 修改1e：字段有注释就带上，格式：字段名 类型 [注释]
            if comment:
                tables.setdefault(table, []).append(f"{col} {dtype} [{comment}]")
            else:
                tables.setdefault(table, []).append(f"{col} {dtype}")

        # ⭐ 修改1f：拼接结果，表名后面带上表注释
        result = []
        for table, cols in tables.items():
            table_comment = table_comments.get(table, "")
            if table_comment:
                # 有表注释：表 表名[表注释](字段1, 字段2, ...)
                result.append(f"表 {table}[{table_comment}]({', '.join(cols)})")
            else:
                # 没有表注释：表 表名(字段1, 字段2, ...)
                result.append(f"表 {table}({', '.join(cols)})")

        return "\n".join(result)


class SimpleRAG:

    def __init__(self, path="knowledge.txt"):
        self.path = path
        self.knowledge = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return ""
        with open(self.path, "r", encoding="utf-8") as f:
            return f.read()

    def retrieve(self, query: str) -> str:
        return self.knowledge[:2000]


# 全局 Doris 实例，供 Tools 模块中的工具函数直接调用
_doris_client = DorisClient(DorisConfig())


# ╔══════════════════════════════════════════════════════════╗
# ║                      Agent 模块                          ║
# ║   每个 chain = 一个 Prompt 模板 + LLM                   ║
# ║   负责具体的 AI 任务：生成SQL、修复SQL、分析、画图       ║
# ╚══════════════════════════════════════════════════════════╝

# ── SQL 生成 Agent ──────────────────────────────────────────
sql_prompt = PromptTemplate.from_template("""
你是一个严格的 Doris SQL 生成器。

【业务知识（优先参考）】
{knowledge}

【数据库结构（必须严格使用）】
{schema}

【任务】
根据用户问题生成 SQL。

================ 强制规则（必须100%遵守） ================

【字段规则】
1. 所有字段名必须从 schema 中逐字复制（禁止改写）
2. 字段名大小写必须完全一致
3. 不允许使用 schema 中不存在的字段
4. 不允许凭空猜测字段
5. 只允许使用提供的表

【SQL规范】
1. 按天统计必须使用 DATE(字段)
2. 必须包含 GROUP BY
3. 字段必须有别名
4. 结果必须是可执行的 Doris SQL
5. 字段命名必须完全一致（包括大小写和下划线）

【输出格式（最重要）】
1. 只允许输出"纯SQL文本"
2. 禁止出现 ``` 或 ```sql
3. 禁止出现 markdown
4. 禁止任何解释说明
5. 第一行必须以 SELECT 开头
6. 最后一行必须以分号结束 ;

========================================================

【错误处理（必须遵守）】
如果无法确认字段是否存在：
只返回：
ERROR: COLUMN NOT FOUND

========================================================

【用户问题】
{question}
""")

sql_chain = sql_prompt | llm


# ── SQL 修复 Agent ──────────────────────────────────────────
sql_fix_prompt = PromptTemplate.from_template("""
你是一个 SQL 修复专家（Doris）。

【原SQL】
{sql}

【报错信息】
{error}

【数据库结构】
{schema}

请修复 SQL，要求：
1. 只返回SQL
2. 修复字段错误 / 表错误 / 语法错误
3. 保持原始业务逻辑

只返回 SQL，不要解释
""")

sql_fix_chain = sql_fix_prompt | llm


# ── 数据分析 Agent ──────────────────────────────────────────
summary_prompt = PromptTemplate.from_template("""
你是一个数据分析师，请根据数据生成简洁结论。

【数据】
{data}

要求：
1. 用中文描述趋势
2. 说明最大值、最小值
3. 一句话总结

不要解释过程
""")

summary_chain = summary_prompt | llm


# ── 图表生成 Agent ──────────────────────────────────────────
echarts_prompt = PromptTemplate.from_template("""
你是数据可视化专家，请根据数据生成 Echarts option JSON。

【数据】
{data}

要求：
1. 返回标准 Echarts option
2. 自动识别 x轴 和 y轴
3. 不要解释

只返回 JSON
""")

echarts_chain = echarts_prompt | llm


# ╔══════════════════════════════════════════════════════════╗
# ║                      工具函数模块                        ║
# ║   辅助函数：格式化、清洗SQL、保存图表                   ║
# ╚══════════════════════════════════════════════════════════╝

def format_table(data: List[Dict]) -> str:
    """把列表数据格式化成对齐的表格字符串，方便终端查看"""
    if not data:
        return "无数据"
    headers = list(data[0].keys())
    lines = ["\t".join(headers)]
    for row in data:
        lines.append("\t".join([str(row[h]) for h in headers]))
    return "\n".join(lines)


def clean_sql(text: str) -> str:
    """清除 LLM 输出中多余的 markdown 代码块标记"""
    text = text.strip()
    if text.startswith("```"):
        text = text.replace("```sql", "").replace("```", "").strip()

    # ⭐ 放在 if 外面，不管有没有 ``` 都会执行
    text = text.replace("，", ",")
    text = text.replace("；", ";")
    text = text.replace("（", "(")
    text = text.replace("）", ")")

    return text


def save_echarts_html(option: dict, filename="chart.html") -> str:
    """把 Echarts option 写入 HTML 文件，返回文件路径"""
    os.makedirs("Echarts/Echarts", exist_ok=True)
    html = f"""
    <html>
    <head>
        <meta charset="utf-8">
        <script src="https://cdn.jsdelivr.net/npm/echarts/dist/echarts.min.js"></script>
    </head>
    <body>
        <div id="main" style="width:1000px;height:600px;"></div>
        <script>
            var chart = echarts.init(document.getElementById('main'));
            var option = {json.dumps(option, ensure_ascii=False)};
            chart.setOption(option);
        </script>
    </body>
    </html>
    """
    path = os.path.join("Echarts/Echarts", filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


# ╔══════════════════════════════════════════════════════════╗
# ║                      Tools 模块                          ║
# ║   用 @tool 装饰器把函数注册成 LLM 可以调用的工具        ║
# ║   LLM 会根据函数的 docstring 决定什么时候调用它         ║
# ╚══════════════════════════════════════════════════════════╝

@tool
def generate_sql(question: str, db_schema: str, knowledge: str = "") -> str:
    """
    根据用户的自然语言问题和数据库结构，生成可执行的 Doris SQL。
    当需要查询数据时调用此工具。
    """
    res = sql_chain.invoke({
        "schema": db_schema,
        "question": question,
        "knowledge": knowledge
    })
    sql = clean_sql(res.content)
    print(f"✅ [generate_sql] 生成SQL:\n{sql}")
    return sql


@tool
def run_sql(sql: str) -> str:
    """
    在 Doris 数据库中执行 SQL 查询，返回 JSON 格式的查询结果。
    在 generate_sql 之后调用此工具获取数据。
    """
    try:
        sql = sql.strip().rstrip(";")
        data = _doris_client.query(sql)
        result = json.dumps(data[:50], ensure_ascii=False, default=str)
        print(f"✅ [run_sql] 执行成功，返回 {len(data)} 条数据")
        return result
    except Exception as e:
        error_msg = f"ERROR: {str(e)}"
        print(f"❌ [run_sql] 执行失败: {str(e)}")
        return error_msg


@tool
def fix_sql(sql: str, error: str, db_schema: str) -> str:
    """
    当 run_sql 返回错误时，根据报错信息修复 SQL。
    修复后需要重新调用 run_sql 执行。
    """
    res = sql_fix_chain.invoke({
        "sql": sql,
        "error": error,
        "schema": db_schema
    })
    fixed_sql = clean_sql(res.content)
    print(f"🛠️ [fix_sql] 修复后SQL:\n{fixed_sql}")
    return fixed_sql


@tool
def summarize_data(data: str) -> str:
    """
    对查询结果进行数据分析，用中文生成趋势结论、最大最小值等摘要。
    在获取数据之后调用此工具。
    """
    res = summary_chain.invoke({"data": data})
    print(f"📝 [summarize_data] 分析完成")
    return res.content


@tool
def draw_chart(data: str) -> str:
    """
    根据查询数据生成 ECharts 图表，保存为 HTML 文件。
    返回文件路径，用浏览器打开即可查看图表。
    """
    res = echarts_chain.invoke({"data": data})
    try:
        chart_option = json.loads(res.content)
        path = save_echarts_html(chart_option)
        print(f"📊 [draw_chart] 图表已生成: {path}")
        return f"图表已生成，文件路径：{path}，请用浏览器打开查看"
    except Exception as e:
        return f"图表生成失败：{str(e)}"


# 把所有工具绑定到 LLM，LLM 就能主动决定调用哪个工具
tools = [generate_sql, run_sql, fix_sql, summarize_data, draw_chart]
llm_with_tools = llm.bind_tools(tools)

# 工具名 → 工具函数 的映射表，方便按名字查找并执行
tool_map = {t.name: t for t in tools}


# ╔══════════════════════════════════════════════════════════╗
# ║                      调度模块                            ║
# ║   SupervisorAgent：负责驱动整个 Tool Call 循环          ║
# ║   ChatBI：对外暴露的入口，整理并输出最终结果            ║
# ╚══════════════════════════════════════════════════════════╝

class SupervisorAgent:

    def __init__(self, doris: DorisClient, rag=None):
        self.doris = doris
        self.rag = rag

    def run(self, query: str) -> Dict:

        print("🧠 [Supervisor] Tool Call 模式启动...")

        schema = self.doris.load_schema_text()
        knowledge = self.rag.retrieve(query) if self.rag else ""

        system_prompt = f"""你是一个数据分析助手，可以调用工具来回答用户的数据问题。

【数据库结构】
{schema}

【业务知识】
{knowledge}

【工作流程】
1. 先调用 generate_sql 生成SQL
2. 调用 run_sql 执行SQL获取数据
3. 如果 run_sql 返回 ERROR，调用 fix_sql 修复后重新执行
4. 调用 summarize_data 分析数据
5. 调用 draw_chart 生成图表
6. 所有步骤完成后直接回复用户结论，不再调用工具

注意：fix_sql 最多调用3次，超过3次直接报告失败。
"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": query}
        ]

        result = {
            "sql":     None,
            "data":    None,
            "chart":   None,
            "summary": None,
            "error":   None
        }

        fix_count = 0

        for i in range(10):

            print(f"\n🔁 第{i+1}轮")

            response = llm_with_tools.invoke(messages)
            messages.append(response)

            # LLM 没有调用工具 → 任务完成，退出循环
            if not response.tool_calls:
                print("🏁 LLM 判断任务已完成，退出循环")
                break

            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]

                print(f"⚡ LLM 调用工具: {tool_name}")
                print(f"   参数: {json.dumps(tool_args, ensure_ascii=False)[:200]}")

                # fix_sql 次数限制，防止死循环
                if tool_name == "fix_sql":
                    fix_count += 1
                    if fix_count > 3:
                        tool_result = "ERROR: SQL修复超过3次，请检查数据库结构是否正确"
                        print("❌ fix_sql 超过3次，强制返回错误")
                    else:
                        tool_result = tool_map[tool_name].invoke(tool_args)
                else:
                    tool_fn = tool_map.get(tool_name)
                    tool_result = tool_fn.invoke(tool_args) if tool_fn else f"工具 {tool_name} 不存在"

                print(f"   结果预览: {str(tool_result)[:150]}...")

                # 收集各步骤结果
                if tool_name == "generate_sql":
                    result["sql"] = tool_result
                elif tool_name == "run_sql":
                    if str(tool_result).startswith("ERROR"):
                        result["error"] = tool_result
                    else:
                        result["data"] = tool_result
                        result["error"] = None
                elif tool_name == "summarize_data":
                    result["summary"] = tool_result
                elif tool_name == "draw_chart":
                    result["chart"] = tool_result

                # 把工具结果还给 LLM，它才知道下一步该做什么
                messages.append({
                    "role":         "tool",
                    "tool_call_id": tool_call["id"],
                    "content":      str(tool_result)
                })

        return result


class ChatBI:

    def __init__(self):
        self.doris = DorisClient(DorisConfig())
        self.rag = SimpleRAG()
        self.supervisor = SupervisorAgent(self.doris, self.rag)

    def run(self, query: str) -> str:

        print("👉 用户问题:", query)

        result = self.supervisor.run(query)

        output = []

        if result.get("sql"):
            output.append(f"【SQL】\n{result['sql']}")

        if result.get("summary"):
            output.append(f"【分析】\n{result['summary']}")

        if result.get("data"):
            try:
                data_list = json.loads(result["data"])
                table = format_table(data_list)
            except:
                table = result["data"]
            output.append(f"【数据】\n{table}")

        if result.get("chart"):
            output.append(f"【图表】\n{result['chart']}")

        if result.get("error"):
            output.append(f"❌ 错误: {result['error']}")

        return "\n\n".join(output)


# ╔══════════════════════════════════════════════════════════╗
# ║                         启动                             ║
# ╚══════════════════════════════════════════════════════════╝

if __name__ == "__main__":

    # ⭐ 修改2：新增打印 schema 的测试，方便确认注释是否正确读取
    print("=" * 50)
    print("测试 Schema 读取（含表注释和字段注释）...")
    test_schema = _doris_client.load_schema_text()
    print(test_schema[:500])   # 只打印前500字符预览
    print("=" * 50)
    print()

    # 先测试模型是否支持 Tool Call
    print("=" * 50)
    print("测试模型是否支持 Tool Call...")
    test_response = llm_with_tools.invoke("帮我查一下数据库里有多少张表")
    print(f"tool_calls: {test_response.tool_calls}")
    print("=" * 50)
    print()

    chatbi = ChatBI()
    query = "统计成型硫化最终结果表每天成型条码数量，按生产时间"
    result = chatbi.run(query)

    print("\n📊 最终输出：\n")
    print(result)
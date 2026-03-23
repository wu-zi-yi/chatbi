## langchain_test_sql（LangChain 版 Text-to-SQL + Doris）

这个目录是你现有 `text_sql` 的 LangChain 版本，实现的功能一致：

- 自然语言问题 -> 生成 Doris SQL
- 自动从 Doris 的 `information_schema` 获取 schema（不需要你手填）
- 执行 SQL 查询 Doris
- 再用大模型把查询结果“用人话解释”（对话式展示）
- 提供网页界面（Flask 返回 HTML）

### 1) 安装依赖

在你的虚拟环境中执行：

```bash
pip install -r langchain_test_sql/requirements.txt
```

### 2) 环境变量

- `DASHSCOPE_API_KEY`：Qwen 的 API Key
- Doris（可选，不配就用代码默认值）：
  - `DORIS_HOST`（默认 `192.168.1.221`）
  - `DORIS_PORT`（默认 `9030`）
  - `DORIS_USER`（默认 `root`）
  - `DORIS_PASSWORD`（默认 `1q!1q!`）
  - `DORIS_DB`（默认 `test`）
- 服务端口：
  - `LANGCHAIN_TEXT_SQL_PORT`（默认 `7100`）

### 3) 启动

在 `Project1\my_code` 目录下执行（推荐用模块方式运行）：

```bash
cd e:\code_py\Project1\my_code
python -m langchain_test_sql.app
```

浏览器打开：

```text
http://127.0.0.1:7100/
```


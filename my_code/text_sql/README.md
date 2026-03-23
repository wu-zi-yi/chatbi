## text_sql 模块说明（Doris Text-to-SQL Demo）

这个目录是一个 **工程化的文本转 SQL 示例**，参考了 SQLBot 的分层思路，做了一个简化版，主要完成：

- 自然语言问题 -> 使用 Qwen 模型生成 Doris SQL
- 连接 Doris 数据库执行 SQL
- 提供后端接口，方便你自己集成到前端或其他服务中

目录结构大致如下：

- `app.py`：Flask 入口，暴露 HTTP 接口
- `db/doris_client.py`：Doris 连接与查询封装
- `llm/qwen_client.py`：调用 Qwen 模型的封装
- `text2sql/service.py`：Text-to-SQL 业务逻辑

### 1. 安装依赖

在你当前虚拟环境中（和其他 Demo 一致），执行：

```bash
pip install flask openai pymysql
```

### 2. 配置环境变量

至少需要：

- `DASHSCOPE_API_KEY`：Qwen 的 API Key（你目前已经在用的那个）
- `DORIS_HOST`：Doris FE 地址，**当前代码默认值为 `192.168.1.221`**
- `DORIS_PORT`：Doris 端口，默认 `9030`
- `DORIS_USER`：Doris 用户名，默认 `root`
- `DORIS_PASSWORD`：Doris 密码，默认 `1q!1q!`
- `DORIS_DB`：默认数据库名，默认 `test`
- `TEXT_SQL_PORT`：本服务端口，默认 `7000`

### 3. 启动服务

在 `Project1\my_code` 这个目录下运行（确保 Python 能找到 `text_sql` 包）：

```bash
cd e:\code_py\Project1\my_code
python -m text_sql.app
```

不推荐用下面这种方式启动（在某些 IDE 里会导致包导入失败）：

```bash
python text_sql/app.py
```

成功后，会在 `7000` 端口启动一个 Flask 服务。

### 4. 接口说明

1. **健康检查**

   - `GET /health`
   - 返回：

   ```json
   {"status": "ok"}
   ```

2. **只生成 SQL**

   - `POST /api/text2sql/generate`
   - 请求 JSON：

   ```json
   {
     "question": "查询最近7天订单数按天统计",
     "schema": "表: orders(id, user_id, amount, created_at)"
   }
   ```

   - 返回：

   ```json
   {"sql": "SELECT ..."}
   ```

3. **执行指定 SQL**

   - `POST /api/text2sql/run`
   - 请求 JSON：

   ```json
   {"sql": "SELECT * FROM orders LIMIT 10"}
   ```

   - 返回：

   ```json
   {"rows": [{}, {}]}
   ```

4. **一站式：问题 -> 生成 SQL -> 查询 Doris**

   - `POST /api/text2sql/chat`
   - 请求 JSON：

   ```json
   {
     "question": "查询每个用户的总消费金额，按金额从高到低排序，取前10个用户",
     "schema": "表: orders(id, user_id, amount, created_at, amount)"
   }
   ```

   - 返回：

   ```json
   {
     "sql": "SELECT ...",
     "rows": [
       {"user_id": 1, "total_amount": 1000}
     ]
   }
   ```

### 5. 下一步可以做什么

- 在你已有的 `qwen_chat_web.py` 前端里，新增一个页面或按钮，调用这里的 `/api/text2sql/chat`，就可以在浏览器里做“对话式查数”。
- 把真实的 Doris 表结构整理成一段文字，传给 `schema` 字段，效果会比没表结构时好很多。


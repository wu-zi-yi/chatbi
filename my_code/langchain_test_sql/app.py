import os

from flask import Flask, jsonify, request

from langchain_test_sql.db.doris_client import DorisClient
from langchain_test_sql.text2sql.service import generate_sql, run_text2sql


INDEX_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>LangChain Doris Text-to-SQL · Qwen</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui;
      background: #f3f4f6;
      color: #111827;
      display: flex;
      flex-direction: column;
      align-items: center;
      min-height: 100vh;
      padding: 16px;
    }
    .chat-container {
      width: 100%;
      max-width: 960px;
      background: #ffffff;
      border-radius: 16px;
      box-shadow: 0 12px 30px rgba(15, 23, 42, 0.12);
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .chat-header {
      padding: 14px 18px;
      border-bottom: 1px solid #e5e7eb;
      display: flex;
      align-items: center;
      justify-content: space-between;
      background: linear-gradient(135deg, #0f766e, #22c55e);
      color: #ecfdf5;
    }
    .chat-header-title { font-size: 15px; font-weight: 600; }
    .chat-header-sub { font-size: 12px; opacity: 0.9; }
    .layout {
      display: grid;
      grid-template-columns: 1.1fr 1.2fr;
      gap: 0;
      min-height: 480px;
    }
    .left-pane {
      border-right: 1px solid #e5e7eb;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .right-pane {
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      background: #f9fafb;
    }
    .field-label { font-size: 12px; color: #6b7280; margin-bottom: 2px; }
    textarea {
      width: 100%;
      resize: vertical;
      min-height: 80px;
      padding: 8px 10px;
      border-radius: 10px;
      border: 1px solid #d1d5db;
      font-size: 13px;
      outline: none;
      background: #ffffff;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas,
        "Liberation Mono", "Courier New", monospace;
    }
    textarea:focus {
      border-color: #4f46e5;
      box-shadow: 0 0 0 1px rgba(79, 70, 229, 0.25);
    }
    .question-area textarea { min-height: 90px; }
    .schema-area textarea { min-height: 120px; }
    .sql-area textarea { min-height: 90px; background: #f9fafb; }
    .result-area {
      flex: 1;
      min-height: 140px;
      border-radius: 10px;
      border: 1px solid #e5e7eb;
      background: #ffffff;
      padding: 8px 10px;
      font-size: 12px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas,
        "Liberation Mono", "Courier New", monospace;
      overflow: auto;
      white-space: pre;
    }
    button {
      padding: 8px 14px;
      border-radius: 999px;
      border: none;
      background: linear-gradient(135deg, #4f46e5, #6366f1);
      color: white;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      box-shadow: 0 8px 18px rgba(55, 48, 163, 0.25);
    }
    button:disabled { opacity: 0.6; cursor: not-allowed; box-shadow: none; }
    .button-row { display: flex; gap: 8px; justify-content: flex-start; margin-top: 4px; }
    .button-secondary { background: #ffffff; color: #4b5563; border: 1px solid #d1d5db; box-shadow: none; }
    .status-row { font-size: 11px; color: #6b7280; display: flex; justify-content: space-between; }
    @media (max-width: 800px) {
      .layout { grid-template-columns: 1fr; }
      .left-pane { border-right: none; border-bottom: 1px solid #e5e7eb; }
    }
  </style>
</head>
<body>
  <div class="chat-container">
    <div class="chat-header">
      <div>
        <div class="chat-header-title">LangChain Doris Text-to-SQL · Qwen</div>
        <div class="chat-header-sub">自然语言提问，LangChain 生成 SQL 并查询 Doris</div>
      </div>
      <div class="status-row">
        <div>LangChain 版服务</div>
      </div>
    </div>
    <div class="layout">
      <div class="left-pane">
        <div class="question-area">
          <div class="field-label">问题（自然语言）</div>
          <textarea id="question" placeholder="例如：2月的销量是多少？"></textarea>
        </div>
        <div class="schema-area">
          <div class="field-label">表结构描述（可选；留空会自动从 Doris 获取）</div>
          <textarea id="schema" placeholder="可不填。想提高准确率也可以填一段你关心的表结构。"></textarea>
        </div>
        <div class="button-row">
          <button id="btnGenerate">只生成 SQL</button>
          <button id="btnChat">生成 SQL 并执行 Doris 查询</button>
        </div>
        <div class="status-row">
          <div id="statusText">就绪</div>
        </div>
      </div>
      <div class="right-pane">
        <div class="sql-area">
          <div class="field-label">生成的 SQL</div>
          <textarea id="sqlOutput" readonly placeholder="这里会显示生成的 Doris SQL"></textarea>
        </div>
        <div>
          <div class="field-label">对话（AI 解读 / 查询结果）</div>
          <div id="resultOutput" class="result-area">欢迎提问，这里会记录你和数据助手的对话。</div>
        </div>
        <div class="button-row">
          <button class="button-secondary" id="btnCopySql">复制 SQL</button>
          <button class="button-secondary" id="btnClear">清空内容</button>
        </div>
      </div>
    </div>
  </div>

  <script>
    (function () {
      var questionEl = document.getElementById("question");
      var schemaEl = document.getElementById("schema");
      var sqlOutputEl = document.getElementById("sqlOutput");
      var resultOutputEl = document.getElementById("resultOutput");
      var btnGenerate = document.getElementById("btnGenerate");
      var btnChat = document.getElementById("btnChat");
      var btnCopySql = document.getElementById("btnCopySql");
      var btnClear = document.getElementById("btnClear");
      var statusText = document.getElementById("statusText");

      var isLoading = false;
      var dialogLines = [];

      function setLoading(loading, text) {
        isLoading = loading;
        btnGenerate.disabled = loading;
        btnChat.disabled = loading;
        statusText.textContent = loading ? (text || "处理中...") : "就绪";
      }

      function safeJsonStringify(obj) {
        try { return JSON.stringify(obj, null, 2); }
        catch (e) { return String(obj || ""); }
      }

      function renderDialog() {
        if (!dialogLines.length) {
          resultOutputEl.textContent = "欢迎提问，这里会记录你和数据助手的对话。";
          return;
        }
        resultOutputEl.textContent = dialogLines.join("\\n\\n");
      }

      function postJson(url, payload) {
        return fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload || {})
        }).then(function (resp) {
          if (!resp.ok) throw new Error("HTTP " + resp.status);
          return resp.json();
        });
      }

      btnGenerate.addEventListener("click", function () {
        if (isLoading) return;
        var q = questionEl.value.trim();
        var s = schemaEl.value.trim();
        if (!q) { alert("请先输入问题"); questionEl.focus(); return; }
        setLoading(true, "正在生成 SQL ...");
        postJson("/api/text2sql/generate", { question: q, schema: s })
          .then(function (data) {
            if (data.error) { statusText.textContent = "生成失败：" + data.error; return; }
            sqlOutputEl.value = data.sql || "";
            statusText.textContent = "已生成 SQL";
          })
          .catch(function (err) {
            console.error(err);
            statusText.textContent = "请求失败：" + err.message;
          })
          .finally(function () { setLoading(false); });
      });

      btnChat.addEventListener("click", function () {
        if (isLoading) return;
        var q = questionEl.value.trim();
        var s = schemaEl.value.trim();
        if (!q) { alert("请先输入问题"); questionEl.focus(); return; }
        setLoading(true, "正在生成 SQL 并查询 ...");
        dialogLines.push("你：" + q);
        renderDialog();
        postJson("/api/text2sql/chat", { question: q, schema: s })
          .then(function (data) {
            if (data.error) {
              statusText.textContent = "执行失败：" + data.error;
              dialogLines[dialogLines.length - 1] += "\\n助手：" + safeJsonStringify(data);
              renderDialog();
              return;
            }
            sqlOutputEl.value = data.sql || "";
            var answer = data.answer || "";
            var rows = data.rows || [];
            var rowsText = rows && rows.length
              ? "\\n\\n（部分原始数据：\\n" + safeJsonStringify(rows) + "）"
              : "\\n\\n（未查询到数据）";
            dialogLines[dialogLines.length - 1] += "\\n助手：" + (answer || "(AI 暂未给出解读)") + rowsText;
            renderDialog();
            statusText.textContent = "完成";
          })
          .catch(function (err) {
            console.error(err);
            statusText.textContent = "请求失败：" + err.message;
          })
          .finally(function () { setLoading(false); });
      });

      btnCopySql.addEventListener("click", function () {
        var sql = sqlOutputEl.value.trim();
        if (!sql) { alert("没有可复制的 SQL"); return; }
        navigator.clipboard.writeText(sql).then(
          function () { statusText.textContent = "SQL 已复制到剪贴板"; },
          function () { statusText.textContent = "复制失败，请手动复制"; }
        );
      });

      btnClear.addEventListener("click", function () {
        questionEl.value = "";
        sqlOutputEl.value = "";
        dialogLines = [];
        renderDialog();
        statusText.textContent = "已清空";
      });
    })();
  </script>
</body>
</html>
"""


def create_app() -> Flask:
    app = Flask(__name__)

    @app.get("/")
    def index():
        return INDEX_HTML

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/api/text2sql/generate")
    def api_generate():
        body = request.get_json(force=True, silent=True) or {}
        question = (body.get("question") or "").strip()
        schema = body.get("schema")
        if not question:
            return jsonify({"error": "question is required"}), 400
        db = DorisClient.from_env()
        try:
            sql = generate_sql(question=question, schema=schema, db_client=db)
        except Exception as exc:  # noqa: B902
            return jsonify({"error": str(exc)}), 500
        return jsonify({"sql": sql})

    @app.post("/api/text2sql/chat")
    def api_chat():
        body = request.get_json(force=True, silent=True) or {}
        question = (body.get("question") or "").strip()
        schema = body.get("schema")
        if not question:
            return jsonify({"error": "question is required"}), 400
        db = DorisClient.from_env()
        try:
            result = run_text2sql(question=question, schema=schema, db_client=db)
        except Exception as exc:  # noqa: B902
            return jsonify({"error": str(exc)}), 500
        return jsonify(result)

    return app


if __name__ == "__main__":
    flask_app = create_app()
    port = int(os.getenv("LANGCHAIN_TEXT_SQL_PORT", "7100"))
    flask_app.run(host="0.0.0.0", port=port, debug=False)


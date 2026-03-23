import os

from flask import Flask, jsonify, request

from text_sql.db.doris_client import DorisClient
from text_sql.llm.qwen_client import qwen_chat_completion
from text_sql.text2sql.service import generate_sql_for_question, run_text2sql


INDEX_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>Doris Text-to-SQL · Qwen</title>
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
    .chat-header-title {
      font-size: 15px;
      font-weight: 600;
    }
    .chat-header-sub {
      font-size: 12px;
      opacity: 0.9;
    }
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
    .field-label {
      font-size: 12px;
      color: #6b7280;
      margin-bottom: 2px;
    }
    textarea {
      width: 100%;
      resize: vertical;
      min-height: 80px;
      padding: 8px 10px;
      border-radius: 10px;
      border: 1px solid #d1d5db;
      font-size: 13px;
      outline: none;
      transition: border-color 0.15s, box-shadow 0.15s, background-color 0.15s;
      background: #ffffff;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas,
        "Liberation Mono", "Courier New", monospace;
    }
    textarea:focus {
      border-color: #4f46e5;
      box-shadow: 0 0 0 1px rgba(79, 70, 229, 0.25);
      background: #ffffff;
    }
    .question-area textarea {
      min-height: 90px;
    }
    .schema-area textarea {
      min-height: 120px;
    }
    .sql-area textarea {
      min-height: 90px;
      background: #f9fafb;
    }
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
      white-space: nowrap;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      box-shadow: 0 8px 18px rgba(55, 48, 163, 0.25);
      transition: transform 0.1s ease, box-shadow 0.1s ease, opacity 0.1s ease;
    }
    button:hover {
      transform: translateY(-1px);
      box-shadow: 0 10px 22px rgba(55, 48, 163, 0.3);
    }
    button:disabled {
      opacity: 0.6;
      cursor: not-allowed;
      box-shadow: none;
      transform: none;
    }
    .button-row {
      display: flex;
      gap: 8px;
      justify-content: flex-start;
      margin-top: 4px;
    }
    .button-secondary {
      background: #ffffff;
      color: #4b5563;
      border: 1px solid #d1d5db;
      box-shadow: none;
    }
    .status-row {
      font-size: 11px;
      color: #6b7280;
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-top: 4px;
    }
    .status-dot {
      width: 6px;
      height: 6px;
      border-radius: 999px;
      margin-right: 6px;
      display: inline-block;
      background: #22c55e;
    }
    .status-badge {
      display: inline-flex;
      align-items: center;
      padding: 2px 8px;
      border-radius: 999px;
      background: #ecfdf5;
      color: #166534;
      border: 1px solid #bbf7d0;
      font-size: 11px;
      gap: 4px;
    }
    .footer-tip {
      margin-top: 4px;
      font-size: 11px;
      color: #9ca3af;
    }
    .loading-dots span {
      display: inline-block;
      width: 4px;
      height: 4px;
      border-radius: 999px;
      background: #6b7280;
      margin-right: 2px;
      animation: blink 1s infinite alternate;
    }
    .loading-dots span:nth-child(2) { animation-delay: 0.2s; }
    .loading-dots span:nth-child(3) { animation-delay: 0.4s; }
    @keyframes blink {
      from { opacity: 0.3; transform: translateY(0); }
      to { opacity: 1; transform: translateY(-1px); }
    }
    @media (max-width: 800px) {
      .layout {
        grid-template-columns: 1fr;
      }
      .left-pane {
        border-right: none;
        border-bottom: 1px solid #e5e7eb;
      }
    }
  </style>
</head>
<body>
  <div class="chat-container">
    <div class="chat-header">
      <div>
        <div class="chat-header-title">Doris Text-to-SQL · Qwen</div>
        <div class="chat-header-sub">自然语言提问，自动生成并执行 Doris SQL</div>
      </div>
      <div class="status-badge">
        <span class="status-dot"></span>
        Text-SQL 服务已启动
      </div>
    </div>
    <div class="layout">
      <div class="left-pane">
        <div class="question-area">
          <div class="field-label">问题（自然语言）</div>
          <textarea id="question" placeholder="例如：查询每个用户的总消费金额，按金额从高到低排序，取前10个用户"></textarea>
        </div>
        <div class="schema-area">
          <div class="field-label">表结构描述（可选，但推荐填写，能大幅提高准确率）</div>
          <textarea id="schema" placeholder="例如：
表 orders(
  id BIGINT,
  user_id BIGINT,
  amount DECIMAL(10,2),
  created_at DATETIME
)"></textarea>
        </div>
        <div class="button-row">
          <button id="btnGenerate">只生成 SQL</button>
          <button id="btnChat">生成 SQL 并执行 Doris 查询</button>
        </div>
        <div class="status-row">
          <div id="statusText">就绪</div>
        </div>
        <div class="footer-tip">
          提示：请确保已配置 <code>DASHSCOPE_API_KEY</code> 和 Doris 连接环境变量，并在后端成功连通 Doris 数据库。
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
        statusText.innerHTML = loading
          ? (text || '处理中 <span class="loading-dots"><span></span><span></span><span></span></span>')
          : '就绪';
      }

      function safeJsonStringify(obj) {
        try {
          return JSON.stringify(obj, null, 2);
        } catch (e) {
          return String(obj || "");
        }
      }

      function postJson(url, payload) {
        return fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload || {})
        }).then(function (resp) {
          if (!resp.ok) {
            throw new Error("HTTP " + resp.status);
          }
          return resp.json();
        });
      }

      btnGenerate.addEventListener("click", function () {
        if (isLoading) return;
        var q = questionEl.value.trim();
        var s = schemaEl.value.trim();
        if (!q) {
          alert("请先输入问题");
          questionEl.focus();
          return;
        }
        setLoading(true, "正在生成 SQL ...");
        postJson("/api/text2sql/generate", { question: q, schema: s })
          .then(function (data) {
            if (data.error) {
              statusText.textContent = "生成失败：" + data.error;
              return;
            }
            sqlOutputEl.value = data.sql || "";
            statusText.textContent = "已生成 SQL";
          })
          .catch(function (err) {
            console.error(err);
            statusText.textContent = "请求失败：" + err.message;
          })
          .finally(function () {
            setLoading(false);
          });
      });

      function renderDialog() {
        if (!dialogLines.length) {
          resultOutputEl.textContent = "欢迎提问，这里会记录你和数据助手的对话。";
          return;
        }
        resultOutputEl.textContent = dialogLines.join("\\n\\n");
      }

      btnChat.addEventListener("click", function () {
        if (isLoading) return;
        var q = questionEl.value.trim();
        var s = schemaEl.value.trim();
        if (!q) {
          alert("请先输入问题");
          questionEl.focus();
          return;
        }
        setLoading(true, "正在生成 SQL、执行查询并生成解读 ...");
        // 先把本轮用户问题追加到对话里
        dialogLines.push("你：" + q);
        renderDialog();
        postJson("/api/text2sql/chat", { question: q, schema: s })
          .then(function (data) {
            if (data.error) {
              statusText.textContent = "执行失败：" + data.error;
              resultOutputEl.textContent = safeJsonStringify(data);
              if (data.sql) {
                sqlOutputEl.value = data.sql;
              }
              return;
            }
            sqlOutputEl.value = data.sql || "";
            var answer = data.answer || "";
            var rows = data.rows || [];
            var rowsText = rows && rows.length
              ? "\\n\\n（部分原始数据：\\n" + safeJsonStringify(rows) + "）"
              : "\\n\\n（未查询到数据）";
            var assistantText = (answer || "(AI 暂未给出解读)") + rowsText;
            dialogLines[dialogLines.length - 1] += "\\n助手：" + assistantText;
            renderDialog();
            statusText.textContent = "已生成 SQL、执行查询并生成解读";
          })
          .catch(function (err) {
            console.error(err);
            statusText.textContent = "请求失败：" + err.message;
          })
          .finally(function () {
            setLoading(false);
          });
      });

      btnCopySql.addEventListener("click", function () {
        var sql = sqlOutputEl.value.trim();
        if (!sql) {
          alert("没有可复制的 SQL");
          return;
        }
        navigator.clipboard.writeText(sql).then(
          function () {
            statusText.textContent = "SQL 已复制到剪贴板";
          },
          function () {
            statusText.textContent = "复制失败，请手动选择复制";
          }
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

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok"})

    @app.route("/api/text2sql/generate", methods=["POST"])
    def api_generate_sql():
        body = request.get_json(force=True, silent=True) or {}
        question = (body.get("question") or "").strip()
        if not question:
            return jsonify({"error": "question is required"}), 400

        db_client = DorisClient.from_env()
        sql = generate_sql_for_question(
            question=question,
            schema=body.get("schema"),
            chat_fn=qwen_chat_completion,
            db_client=db_client,
        )
        return jsonify({"sql": sql})

    @app.route("/api/text2sql/run", methods=["POST"])
    def api_run_sql():
        body = request.get_json(force=True, silent=True) or {}
        sql = (body.get("sql") or "").strip()

        if not sql:
            return jsonify({"error": "sql is required"}), 400

        client = DorisClient.from_env()
        try:
            rows = client.query(sql)
        except Exception as exc:  # noqa: B902
            return jsonify({"error": f"doris_error: {exc}"}), 500

        return jsonify({"rows": rows})

    @app.route("/api/text2sql/chat", methods=["POST"])
    def api_chat_text2sql():
        body = request.get_json(force=True, silent=True) or {}
        question = (body.get("question") or "").strip()

        if not question:
            return jsonify({"error": "question is required"}), 400

        client = DorisClient.from_env()

        try:
            result = run_text2sql(
                question=question,
                schema=body.get("schema"),
                chat_fn=qwen_chat_completion,
                db_client=client,
            )
            # 基于 SQL 与原始行数据，让大模型生成一段自然语言回答
            rows_preview = result.get("rows", [])
            preview_text = ""
            if rows_preview:
                # 只截取前几行，避免上下文太大
                from itertools import islice

                sample = list(islice(rows_preview, 5))
                preview_text = f"部分查询结果示例（最多 5 行）：\n{sample}"
            else:
                preview_text = "查询结果为空。"

            explain_messages = [
                {
                    "role": "system",
                    "content": (
                        "你是一个数据分析助手。请根据用户的问题、生成的 SQL 以及查询结果，"
                        "用简洁的中文口语化方式回答用户的问题。如果结果为空，要说明可能的原因。"
                        "回答中不要重复完整 SQL，只需给出结论和必要的说明。"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"用户问题：{question}\n\n"
                        f"生成的 Doris SQL：\n{result.get('sql', '')}\n\n"
                        f"查询结果：\n{preview_text}\n\n"
                        "请用自然语言帮我解释这个结果，直接对用户说。"
                    ),
                },
            ]
            answer = qwen_chat_completion(explain_messages)
            result["answer"] = answer
        except Exception as exc:  # noqa: B902
            return jsonify({"error": str(exc)}), 500

        return jsonify(result)

    return app


if __name__ == "__main__":
    flask_app = create_app()
    port = int(os.getenv("TEXT_SQL_PORT", "7000"))
    flask_app.run(host="0.0.0.0", port=port, debug=False)


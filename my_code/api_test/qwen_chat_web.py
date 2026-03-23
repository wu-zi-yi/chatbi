import os
from openai import OpenAI
from flask import Flask, request, jsonify


client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

app = Flask(__name__)


INDEX_HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>本地对话界面 - Qwen Plus</title>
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
      max-width: 840px;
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
    .chat-messages {
      flex: 1;
      padding: 16px;
      overflow-y: auto;
      background: #f9fafb;
    }
    .message {
      display: flex;
      margin-bottom: 10px;
    }
    .message.assistant { justify-content: flex-start; }
    .message.user { justify-content: flex-end; }
    .bubble {
      max-width: 82%;
      padding: 10px 12px;
      border-radius: 12px;
      font-size: 14px;
      line-height: 1.5;
      word-wrap: break-word;
      white-space: pre-wrap;
    }
    .assistant .bubble {
      background: #ecfeff;
      color: #0f172a;
      border: 1px solid #bae6fd;
      border-bottom-left-radius: 4px;
    }
    .user .bubble {
      background: #4f46e5;
      color: #eef2ff;
      border-bottom-right-radius: 4px;
    }
    .message-meta {
      font-size: 11px;
      color: #6b7280;
      margin-bottom: 3px;
    }
    .assistant .message-meta { text-align: left; margin-left: 2px; }
    .user .message-meta { text-align: right; margin-right: 2px; }
    .chat-input-area {
      border-top: 1px solid #e5e7eb;
      padding: 10px 12px;
      background: #f9fafb;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .input-row {
      display: flex;
      gap: 8px;
      align-items: flex-end;
    }
    textarea {
      flex: 1;
      resize: none;
      min-height: 48px;
      max-height: 120px;
      padding: 8px 10px;
      border-radius: 10px;
      border: 1px solid #d1d5db;
      font-size: 14px;
      outline: none;
      transition: border-color 0.15s, box-shadow 0.15s, background-color 0.15s;
      background: #ffffff;
    }
    textarea:focus {
      border-color: #4f46e5;
      box-shadow: 0 0 0 1px rgba(79, 70, 229, 0.25);
      background: #ffffff;
    }
    button {
      padding: 8px 14px;
      border-radius: 999px;
      border: none;
      background: linear-gradient(135deg, #4f46e5, #6366f1);
      color: white;
      font-size: 14px;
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
    .status-row {
      font-size: 12px;
      color: #6b7280;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 2px;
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
    .status-text {
      font-size: 12px;
    }
    .footer-tip {
      margin-top: 10px;
      font-size: 11px;
      color: #9ca3af;
      text-align: center;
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
    @media (max-width: 600px) {
      .chat-container {
        border-radius: 12px;
      }
      .chat-header-title {
        font-size: 14px;
      }
    }
  </style>
</head>
<body>
  <div class="chat-container">
    <div class="chat-header">
      <div>
        <div class="chat-header-title">本地聊天界面 · Qwen Plus</div>
        <div class="chat-header-sub">通过浏览器与大模型对话（运行在本机）</div>
      </div>
      <div class="status-badge">
        <span class="status-dot"></span>
        本地服务已启动
      </div>
    </div>

    <div id="messages" class="chat-messages"></div>

    <div class="chat-input-area">
      <div class="input-row">
        <textarea id="input" placeholder="输入你的问题，按 Enter 发送，Shift+Enter 换行"></textarea>
        <button id="sendBtn">
          <span id="sendLabel">发送</span>
        </button>
      </div>
      <div class="status-row">
        <div class="status-text" id="statusText">就绪</div>
        <div class="footer-tip">提示：如果页面无法回复，请检查环境变量 DASHSCOPE_API_KEY 是否已经配置。</div>
      </div>
    </div>
  </div>

  <script>
    (function () {
      var messagesEl = document.getElementById("messages");
      var inputEl = document.getElementById("input");
      var sendBtn = document.getElementById("sendBtn");
      var sendLabel = document.getElementById("sendLabel");
      var statusText = document.getElementById("statusText");

      var isSending = false;
      var history = [];

      function appendMessage(role, content) {
        var wrapper = document.createElement("div");
        wrapper.className = "message " + role;

        var inner = document.createElement("div");
        var meta = document.createElement("div");
        meta.className = "message-meta";
        meta.textContent = role === "user" ? "你" : "助手";

        var bubble = document.createElement("div");
        bubble.className = "bubble";
        bubble.textContent = content;

        inner.appendChild(meta);
        inner.appendChild(bubble);
        wrapper.appendChild(inner);
        messagesEl.appendChild(wrapper);

        messagesEl.scrollTop = messagesEl.scrollHeight;
      }

      function setLoading(loading) {
        isSending = loading;
        sendBtn.disabled = loading;
        if (loading) {
          sendLabel.textContent = "思考中...";
          statusText.innerHTML =
            '模型生成中 <span class="loading-dots"><span></span><span></span><span></span></span>';
        } else {
          sendLabel.textContent = "发送";
          statusText.textContent = "就绪";
        }
      }

      function sendMessage() {
        if (isSending) return;

        var text = inputEl.value.trim();
        if (!text) return;

        appendMessage("user", text);
        history.push({ role: "user", content: text });
        inputEl.value = "";

        setLoading(true);

        var payload = JSON.stringify({
          message: text,
          history: history
        });

        fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: payload
        })
          .then(function (resp) {
            if (!resp.ok) {
              throw new Error("HTTP " + resp.status);
            }
            return resp.json();
          })
          .then(function (data) {
            var reply = data.reply || "(模型未返回内容)";
            appendMessage("assistant", reply);
            history.push({ role: "assistant", content: reply });
          })
          .catch(function (err) {
            console.error(err);
            appendMessage(
              "assistant",
              "请求失败，请检查后端服务是否正常运行，以及是否正确配置 DASHSCOPE_API_KEY。\\n错误信息: " +
                err.message
            );
          })
          .finally(function () {
            setLoading(false);
            inputEl.focus();
          });
      }

      sendBtn.addEventListener("click", sendMessage);

      inputEl.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          sendMessage();
        }
      });

      appendMessage("assistant", "你好，我是基于 Qwen Plus 的本地聊天助手，有什么想问的可以直接输入～");
    })();
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    return INDEX_HTML


@app.post("/chat")
def chat():
    data = request.get_json(force=True, silent=True) or {}
    user_message = (data.get("message") or "").strip()
    history = data.get("history") or []

    if not user_message:
        return jsonify({"error": "empty message"}), 400

    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
    ]

    for item in history[-10:]:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": user_message})

    try:
        completion = client.chat.completions.create(
            model="qwen-plus",
            messages=messages,
        )
        reply = completion.choices[0].message.content
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"reply": reply})


if __name__ == "__main__":
    port = int(os.getenv("PORT") or 5000)
    app.run(host="0.0.0.0", port=5000, debug=False)


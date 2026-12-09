<!-- Mooneye AI chat widget -->
<style>
  #mb-btn{position:fixed;bottom:20px;right:20px;width:58px;height:58px;border-radius:50%;border:none;
    background:#111;color:#fff;font-size:26px;cursor:pointer;z-index:99999;box-shadow:0 4px 14px rgba(0,0,0,.25)}
  #mb-box{position:fixed;bottom:90px;right:20px;width:340px;max-width:calc(100vw - 40px);height:460px;
    max-height:calc(100vh - 120px);background:#fff;border-radius:14px;box-shadow:0 8px 30px rgba(0,0,0,.25);
    display:none;flex-direction:column;overflow:hidden;z-index:99999;font-family:inherit;font-size:14px}
  #mb-head{background:#111;color:#fff;padding:12px 14px;font-weight:600}
  #mb-msgs{flex:1;overflow-y:auto;padding:12px;background:#fafafa}
  .mb-m{margin:6px 0;padding:8px 11px;border-radius:12px;max-width:85%;line-height:1.4;white-space:pre-wrap;word-wrap:break-word}
  .mb-bot{background:#fff;border:1px solid #e5e5e5}
  .mb-user{background:#111;color:#fff;margin-left:auto}
  .mb-m a{color:#b8860b;text-decoration:underline}
  #mb-form{display:flex;border-top:1px solid #eee}
  #mb-in{flex:1;border:none;padding:12px;font-size:14px;outline:none}
  #mb-send{border:none;background:#111;color:#fff;padding:0 16px;cursor:pointer}
</style>

<button id="mb-btn" aria-label="Chat with us">💬</button>
<div id="mb-box">
  <div id="mb-head">Mooneye Jewellery Assistant</div>
  <div id="mb-msgs"></div>
  <form id="mb-form">
    <input id="mb-in" placeholder="Ask about rings, pendants, gifts..." autocomplete="off" maxlength="500">
    <button id="mb-send" type="submit">Send</button>
  </form>
</div>

<script>
(function () {
  var API = "https://YOUR-APP.onrender.com/chat";   // <-- your Render URL + /chat

  var box = document.getElementById("mb-box"), msgs = document.getElementById("mb-msgs"),
      form = document.getElementById("mb-form"), input = document.getElementById("mb-in");

  var sid;
  try { sid = localStorage.getItem("mb_sid"); } catch (e) {}
  if (!sid) {
    sid = "s" + Date.now() + Math.random().toString(36).slice(2, 8);
    try { localStorage.setItem("mb_sid", sid); } catch (e) {}
  }

  function esc(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function format(t) {
    return esc(t)
      .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
      .replace(/(https?:\/\/[^\s<)]+)/g, '<a href="$1" target="_blank" rel="noopener">View product</a>');
  }
  function add(text, who) {
    var d = document.createElement("div");
    d.className = "mb-m " + (who === "user" ? "mb-user" : "mb-bot");
    d.innerHTML = who === "user" ? esc(text) : format(text);
    msgs.appendChild(d);
    msgs.scrollTop = msgs.scrollHeight;
    return d;
  }

  document.getElementById("mb-btn").onclick = function () {
    var open = box.style.display === "flex";
    box.style.display = open ? "none" : "flex";
    if (!open && !msgs.children.length) add("Hi! 👋 Looking for something special? Tell me what you need and your budget.", "bot");
    if (!open) input.focus();
  };

  form.onsubmit = function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text) return;
    add(text, "user");
    input.value = "";
    var wait = add("Typing...", "bot");
    fetch(API, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sid, message: text })
    })
      .then(function (r) { return r.json(); })
      .then(function (d) { wait.innerHTML = format(d.reply || "Sorry, something went wrong."); })
      .catch(function () { wait.textContent = "Sorry, I couldn't connect. Please try again."; });
  };
})();
</script>

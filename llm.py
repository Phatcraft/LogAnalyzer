from lib.converting import converting
from lib.analyze import analyze
from lib.result import result
import os
import subprocess
import sys
import threading
import uuid

from flask import Flask, abort, redirect, render_template_string, request, url_for

from flask import Flask, abort, redirect, render_template_string, request, url_for

app = Flask(__name__)
jobs = {}
busy = threading.Lock()  # mỗi lần chỉ chạy 1 phân tích (Ollama chạy local)

PAGE = """
<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{% if job and job.state in ('converting', 'analyzing') %}<meta http-equiv="refresh" content="3">{% endif %}
<title>Phân tích log xác thực</title>
<style>
:root { color-scheme: light dark; --bg:#eef2f4; --card:#fff; --ink:#14232d; --line:#c6d2d9; --accent:#0b6e75; --bad:#b4232f; }
@media (prefers-color-scheme: dark) { :root { --bg:#101a20; --card:#17252d; --ink:#e3edf1; --line:#314650; --accent:#4fc3c9; --bad:#ff8087; } }
body { margin:0 auto; max-width:60rem; padding:2rem 1rem; background:var(--bg); color:var(--ink); font:16px/1.5 system-ui, sans-serif; }
form, article { background:var(--card); border:1px solid var(--line); border-radius:6px; padding:1rem; margin-bottom:1rem; }
article { border-left:5px solid var(--bad); }
label { display:block; margin-bottom:.8rem; }
input { box-sizing:border-box; width:100%; padding:.5rem; font:inherit; }
button { padding:.6rem 1.4rem; font:inherit; border:0; border-radius:4px; background:var(--accent); color:var(--bg); cursor:pointer; }
pre { overflow-x:auto; font-size:.85rem; }
h2 { font-size:1.1rem; margin:0; overflow-wrap:anywhere; }
.error { color:var(--bad); }
.pick { display:flex; gap:.5rem; }
.pick button { white-space:nowrap; }
progress { width:100%; }
</style>
</head>
<body>
<h1>Phân tích log xác thực bằng LLM</h1>
<form method="post" action="{{ url_for('start') }}">
  <label>Đường dẫn file auth (.gz)
    <span class="pick"><input name="auth" required placeholder="D:\\data\\auth.txt.gz" value="{{ job.auth if job }}">
      <button type="button" data-target="auth">Chọn file</button></span></label>
  <label>Đường dẫn file redteam (.gz)
    <span class="pick"><input name="red" required placeholder="D:\\data\\redteam.txt.gz" value="{{ job.red if job }}">
      <button type="button" data-target="red">Chọn file</button></span></label>
  <label>Số bản ghi tối đa cần phân tích (0 = tất cả)
    <input name="limit" type="number" min="0" value="{{ job.limit if job else 20 }}"></label>
  <button>Phân tích</button>
</form>

{% if error %}<p class="error">{{ error }}</p>{% endif %}

{% if job %}
  {% if job.state == 'converting' %}
    <p>Đang lọc và chuyển đổi log. File lớn có thể mất vài phút.</p><progress></progress>
  {% elif job.state == 'analyzing' %}
    <p>Model đang phân tích: {{ done }}/{{ job.total }} bản ghi.</p>
    <progress value="{{ done }}" max="{{ job.total or 1 }}"></progress>
  {% elif job.state == 'error' %}
    <p class="error">Phân tích thất bại: {{ job.error }}</p>
  {% else %}
    <p>Đã phân tích {{ job.total }} bản ghi, phát hiện {{ job.findings|length }} host đáng ngờ.</p>
    {% for item in job.findings %}
      <article>
        <h2>{{ item.host }}</h2>
        <p>{{ item.reason }}</p>
        <pre>{{ item.events|join('\n') }}</pre>
      </article>
    {% endfor %}
  {% endif %}
{% endif %}
<script>
document.querySelectorAll('[data-target]').forEach(btn => {
  btn.addEventListener('click', async () => {
    btn.disabled = true;
    try {
      const res = await fetch('/browse', { method: 'POST' });
      if (!res.ok) throw new Error();
      const { path } = await res.json();
      if (path) document.querySelector(`[name="${btn.dataset.target}"]`).value = path;
    } catch {
      alert('Không mở được hộp thoại chọn file. Hãy nhập đường dẫn thủ công.');
    } finally {
      btn.disabled = false;
    }
  });
});
</script>
</body>
</html>
"""


def count_lines(path):
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        return sum(1 for _ in f)


def run(job):
    try:
        data = os.path.join(job["dir"], "lanl.jsonl")
        converting(auth=job["auth"], red=job["red"], out=data)

        total = count_lines(data)
        job["total"] = min(total, job["limit"]) if job["limit"] else total
        job["state"] = "analyzing"
        analyze(path=data, out=job["out"], limit=job["limit"])

        job["findings"] = result(job["out"])
        job["state"] = "done"
    except Exception as e:
        app.logger.exception("Job lỗi")
        job["error"] = f"{type(e).__name__}: {e}"
        job["state"] = "error"
    finally:
        busy.release()


# Chạy tkinter ở tiến trình riêng để không xung đột với luồng của Flask
DIALOG = """
import sys, tkinter
from tkinter import filedialog
root = tkinter.Tk()
root.withdraw()
root.attributes("-topmost", True)
path = filedialog.askopenfilename(filetypes=[("Gzip", "*.gz"), ("Tất cả", "*.*")])
sys.stdout.buffer.write(path.encode("utf-8"))
"""


@app.post("/browse")
def browse():
    proc = subprocess.run([sys.executable, "-X", "utf8", "-c", DIALOG], capture_output=True)
    if proc.returncode != 0:
        app.logger.error(proc.stderr.decode(errors="replace"))
        abort(500)
    return {"path": proc.stdout.decode("utf-8")}


@app.get("/")
def index():
    return render_template_string(PAGE, job=None)


@app.post("/")
def start():
    # Bỏ dấu nháy khi dùng "Copy as path" trên Windows
    auth = request.form["auth"].strip().strip('"')
    red = request.form["red"].strip().strip('"')
    limit = max(request.form.get("limit", 20, type=int), 0)

    for path in (auth, red):
        if not os.path.isfile(path):
            return render_template_string(PAGE, job=None, error=f"Không tìm thấy file: {path}")
    if not busy.acquire(blocking=False):
        return render_template_string(PAGE, job=None, error="Đang có một phân tích khác chạy. Hãy đợi xong.")

    job_id = uuid.uuid4().hex
    folder = os.path.join("runs", job_id)
    os.makedirs(folder)
    jobs[job_id] = {"auth": auth, "red": red, "limit": limit, "dir": folder,
                    "out": os.path.join(folder, "results.jsonl"),
                    "state": "converting", "total": 0}
    threading.Thread(target=run, args=(jobs[job_id],), daemon=True).start()
    return redirect(url_for("status", job_id=job_id))


@app.get("/job/<job_id>")
def status(job_id):
    job = jobs.get(job_id) or abort(404)
    return render_template_string(PAGE, job=job, done=count_lines(job["out"]))


if __name__ == "__main__":
    # Chỉ mở trên máy cục bộ vì web đọc file theo đường dẫn người dùng nhập
    app.run(host="127.0.0.1", port=5000)

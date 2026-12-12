"""Records the tutorial video by driving the real UI inside a virtual X display.

    xvfb-run -a -s "-screen 0 1280x860x24" python scripts/record_demo.py

The AI is real (local Ollama). Telegram is SIMULATED by a local server, so no real bot,
token or chat is used. Needs ffmpeg. Output: docs/video/tutorial-pt.mp4
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
MODEL = os.environ.get("DEMO_MODEL", "llama3.2:latest")
WIDTH, APP_H, HEIGHT = 1280, 780, 860

work = Path(tempfile.mkdtemp(prefix="tn-video-"))
os.environ["TELEGRAM_NOTIFIER_HOME"] = str(work / "state")
os.environ["LANG"] = os.environ["LC_ALL"] = "pt_BR.UTF-8"
logs, project = work / "loja-demo" / "logs", work / "loja-demo" / "projeto"
logs.mkdir(parents=True)
project.mkdir(parents=True)
(logs / "app.log").write_text("\n".join([
    "2026-12-11T10:00:01 INFO [10.0.0.5] GET /home 200 12ms",
    "2026-12-11T10:00:04 WARN [203.0.113.66] Failed login for user admin (wrong password)",
    "2026-12-11T10:00:05 WARN [203.0.113.66] Failed login for user admin (wrong password)",
    "2026-12-11T10:00:06 WARN [203.0.113.66] Failed login for user admin (wrong password)",
    "2026-12-11T10:00:09 ERROR [203.0.113.66] GET /products?id=1' OR '1'='1 500 SQL syntax error",
    "2026-12-11T10:00:12 ERROR [10.0.0.8] Database connection refused: too many connections",
]) + "\n")
(project / "app.py").write_text('''import hashlib, sqlite3
from flask import Flask, request

app = Flask(__name__)
SECRET_KEY = "demo-super-secret-key-123"

@app.route("/login", methods=["POST"])
def login():
    user = request.form["user"]
    pwd = hashlib.md5(request.form["password"].encode()).hexdigest()
    row = sqlite3.connect("u.db").execute(
        "SELECT * FROM users WHERE name='" + user + "' AND pwd='" + pwd + "'").fetchone()
    return "ok" if row else "denied"

if __name__ == "__main__":
    app.run(debug=True)
''')

# ---- fake Telegram ------------------------------------------------------------------
received: list[str] = []
polls = {"n": 0}


class FakeTelegram(BaseHTTPRequestHandler):
    def _reply(self, result):
        body = json.dumps({"ok": True, "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.endswith("getMe"):
            self._reply({"username": "meu_notificador_demo_bot"})
        elif self.path.endswith("getUpdates"):
            polls["n"] += 1
            self._reply([] if polls["n"] < 3 else [{"update_id": 1, "message": {
                "chat": {"id": 111222333, "first_name": "Demo", "type": "private"}, "text": "/start"}}])
        else:
            self._reply({"url": ""})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        received.append(data["text"])
        self._reply({})

    def log_message(self, *a):
        pass


server = HTTPServer(("127.0.0.1", 0), FakeTelegram)
threading.Thread(target=server.serve_forever, daemon=True).start()

import customtkinter as ctk  # noqa: E402

from telegram_notifier.app import AppController  # noqa: E402
from telegram_notifier.infrastructure.telegram_client import TelegramClient  # noqa: E402
from telegram_notifier.ui import tk_safety  # noqa: E402
from telegram_notifier.ui.main_window import MainWindow  # noqa: E402

TelegramClient.API = f"http://127.0.0.1:{server.server_port}"

c = AppController()
w = MainWindow(c)
c.window = w
tk_safety.install(w)
w.minsize(WIDTH, APP_H)
w.geometry(f"{WIDTH}x{APP_H}+0+0")
w.configure(cursor="left_ptr")

caption = ctk.CTkToplevel(w)
caption.overrideredirect(True)
caption.geometry(f"{WIDTH}x{HEIGHT - APP_H}+0+{APP_H}")
caption.configure(fg_color="#000000")
caption_label = ctk.CTkLabel(caption, text="", text_color="#ffffff", font=ctk.CTkFont(size=20, weight="bold"),
                             wraplength=WIDTH - 60)
caption_label.pack(expand=True)

fast: list[list[float]] = []      # [start, end] seconds of the recording to speed up
recorder = None
t0 = 0.0
pointer = [640, 400]


def say(text: str) -> None:
    caption_label.configure(text=text)
    caption.lift()


def shot(name: str) -> None:
    """Screenshot for the README (app area only, without the caption bar)."""
    w.update()
    folder = ROOT / "docs" / "images"
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["import", "-window", "root", "-crop", f"{WIDTH}x{APP_H}+0+0", "+repage",
                    "-colors", "128", str(folder / f"{name}.png")], check=False)


def toplevel():
    tops = [x for x in w.winfo_children() if x.winfo_class() == "Toplevel" and x is not caption]
    return tops[-1] if tops else None


def move(x: int, y: int):
    sx, sy = pointer
    for i in range(1, 15):
        k = i / 14
        k = k * k * (3 - 2 * k)
        w.event_generate("<Motion>", warp=True, x=int(sx + (x - sx) * k) - w.winfo_rootx(),
                         y=int(sy + (y - sy) * k) - w.winfo_rooty())
        yield 35
    pointer[:] = [x, y]


def point(widget):
    w.update_idletasks()
    yield from move(widget.winfo_rootx() + widget.winfo_width() // 2,
                    widget.winfo_rooty() + widget.winfo_height() // 2)


def click(button, pause=700):
    yield from point(button)
    yield 250
    canvas = button._canvas
    canvas.event_generate("<Enter>")
    canvas.event_generate("<ButtonRelease-1>", x=5, y=5)
    yield pause


def typing(entry, text: str):
    yield from point(entry)
    for ch in text:
        entry.insert("end", ch)
        yield 35
    yield 500


def wait_for(condition, limit=600):
    """Waits for a slow operation; that stretch of the video is accelerated."""
    start = time.time() - t0
    end = time.time() + limit
    while not condition() and time.time() < end:
        yield 300
    fast.append([start + 3, time.time() - t0 - 0.5])
    yield 800


def scroll(frame, to: float):
    canvas = frame._parent_canvas
    start = canvas.yview()[0]
    for i in range(1, 21):
        canvas.yview_moveto(start + (to - start) * i / 20)
        yield 50
    yield 600


def buttons(widget, text):
    for child in widget.winfo_children():
        if isinstance(child, ctk.CTkButton) and child.cget("text") == text:
            yield child
        yield from buttons(child, text)


def button(widget, key):
    return next(buttons(widget, c.tr.t(key)))


def place(win, width):
    win.geometry(f"+{(WIDTH - width) // 2}+10")
    win.configure(cursor="left_ptr")


def phone(seconds: int, title: str):
    """Shows what the (simulated) Telegram server actually received from the app."""
    win = ctk.CTkToplevel(w)
    win.overrideredirect(True)
    win.geometry(f"560x660+{WIDTH - 590}+60")
    win.configure(fg_color="#17212b")
    ctk.CTkLabel(win, text=title, font=ctk.CTkFont(size=15, weight="bold"), text_color="#5eb5f7").pack(pady=8)
    box = ctk.CTkTextbox(win, wrap="word", fg_color="#2b5278", text_color="#ffffff", font=ctk.CTkFont(size=13))
    box.pack(fill="both", expand=True, padx=14, pady=(0, 14))
    text = received[-1] if received else "(nenhuma mensagem)"
    box.insert("1.0", re.sub("[\U00010000-\U0010ffff️]", "", text))   # Tk cannot draw color emoji
    win.lift()
    yield seconds * 1000
    win.destroy()


def script():
    global recorder, t0
    yield 1500
    out = work / "raw.mp4"
    recorder = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "x11grab", "-framerate", "12",
         "-video_size", f"{WIDTH}x{HEIGHT}", "-i", os.environ["DISPLAY"],
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE)
    t0 = time.time()

    say("Notificador do Telegram: monitora logs e revisa código com IA local. (Telegram SIMULADO nesta gravação)")
    yield 5000
    c.open_setup()
    yield 700
    wiz = toplevel()
    place(wiz, 700)
    say("Na primeira execução, o assistente guiado abre sozinho. Passo 1: escolher o idioma.")
    yield 3500
    shot("01-idioma")
    yield from click(wiz.next_btn)
    say("São três etapas: modelo de IA, bot do Telegram e o primeiro item.")
    yield 3500
    yield from click(wiz.next_btn)

    panel = wiz.steps[2].panel
    say("Escolha um modelo instalado no Ollama. Modelos menores usam menos memória.")
    yield 2000
    yield from point(panel.model)
    panel.model.set(MODEL)
    yield 1500
    say("“Validar modelo” carrega o modelo e faz uma pergunta de teste antes de avançar.")
    yield from click(panel.validate_btn, 1000)
    yield from wait_for(lambda: panel.validated)
    say("Modelo validado.")
    yield 2500
    shot("02-modelo")
    yield from click(wiz.next_btn, 1500)

    step = wiz.steps[3]
    panel = step.panel
    carousel = next(x for x in panel.master.winfo_children() if x.__class__.__name__ == "TutorialCarousel")
    say("Telegram: um guia ilustrado mostra o que fazer dentro do aplicativo.")
    yield 3000
    for text in ("Envie /newbot ao @BotFather.", "Copie o token que o BotFather devolve.",
                 "Abra o seu bot e clique em INICIAR.", "Volte ao app para detectar o seu chat."):
        yield from click(carousel.next, 300)
        say(text)
        yield 2500
        if text.startswith("Abra o seu bot"):
            shot("03-telegram-guia")
    yield from scroll(wiz.body, 0.55)
    say("Cole o token (aqui, um token fictício) e valide o bot.")
    yield from typing(panel.token, "123456789:TOKEN-FICTICIO-DEMO")
    yield from click(panel.bot_btn, 2000)
    yield from scroll(wiz.body, 1.0)
    say("“Detectar meu chat” espera a sua mensagem /start e preenche o chat ID sozinho.")
    yield from click(panel.detect_btn, 500)
    yield from wait_for(lambda: bool(panel.chat.get()), 30)
    yield 1500
    say("Envie uma mensagem de teste para confirmar.")
    send = next(buttons(panel, c.tr.t("set.send_test")))
    yield from click(send, 1500)
    shot("04-telegram-teste")
    yield from phone(3, "Telegram (SIMULADO)")
    yield from click(wiz.next_btn, 1200)
    say("Configuração pronta. Agora vamos criar o primeiro item.")
    yield 2000
    yield from click(wiz.next_btn, 1500)

    wiz = toplevel()
    place(wiz, 680)
    state = wiz.steps[0].s
    say("Cada item avisa uma única pessoa: o chat ID já vem preenchido.")
    yield from typing(state.name, "Loja Demo")
    yield 2000
    yield from click(wiz.next_btn)
    say("Escolha o que vigiar: logs, um projeto ou os dois.")
    yield 1500
    switches = [x for f in wiz._frames[1].winfo_children() for x in f.winfo_children() if isinstance(x, ctk.CTkSwitch)]
    yield from point(switches[1])
    switches[1].toggle()
    yield 2000
    yield from click(wiz.next_btn)

    say("Logs: escolha a pasta. As regras já vêm com um prompt pronto.")
    state.log_folder.set(str(logs))
    yield 3000
    menu = state.log_rules.preset_menu
    say("Há outros prompts prontos: autenticação, erros, dados sensíveis...")
    for key in ("auth", "errors", "security"):
        yield from point(menu)
        state.log_rules.use_preset(c.tr.t(f"preset.log.{key}.name"))
        yield 2200
    shot("05-item-logs")
    yield from click(wiz.next_btn)

    say("Projeto: escolha a pasta e um prompt pronto de revisão de código.")
    state.project_folder.set(str(project))
    yield 2000
    menu = state.static_rules.preset_menu
    for key in ("injection", "owasp"):
        yield from point(menu)
        state.static_rules.use_preset(c.tr.t(f"preset.static.{key}.name"))
        yield 2200
    yield from scroll(wiz.body, 1.0)
    say("A frequência do relatório é opcional. Sem ela, a análise é somente manual.")
    yield from point(state.freq)
    state.freq.set(c.tr.t("val.every", n=15))
    yield 3000
    shot("06-item-projeto")
    yield from click(wiz.next_btn)
    say("A revisão explica em linguagem simples o que vai acontecer.")
    yield 4500
    shot("07-revisao")
    yield from click(wiz.next_btn, 1500)

    say("O item aparece na lista. Vamos iniciar o monitoramento pela página Início.")
    yield 3000
    yield from click(w.nav["home"])
    yield from click(w.run_btn, 500)
    say("Antes de começar, o app confere se o modelo carrega. Depois verifica os logs.")
    yield from wait_for(lambda: c.runner.running and not c.ops and c.runner._last_done)
    if len(received) > 1:
        say("Alerta de log enviado. Veja a mensagem que o app mandou.")
        yield from phone(7, "Telegram (SIMULADO): alerta de log")
    else:
        say("Nesta execução o modelo não apontou problemas nos logs, então nenhum alerta foi enviado.")
        yield 4000
    yield from click(w.nav["items"])
    say("Cada item mostra a contagem regressiva para a próxima execução.")
    yield 4000
    shot("08-itens")
    before = len(received)
    analyze = next(buttons(w.pages["items"], c.tr.t("tb.analyze")))
    say("Também dá para analisar o projeto na hora. Acompanhe o progresso.")
    yield from click(analyze, 2500)
    shot("09-progresso")
    yield from wait_for(lambda: len(received) > before and not c.ops)
    say("Análise concluída: o relatório foi enviado.")
    yield from phone(8, "Telegram (SIMULADO): relatório do projeto")

    yield from click(w.nav["findings"])
    say("A página Achados lista severidade, local, descrição e recomendação. Revise: a IA pode errar.")
    yield 3000
    shot("10-achados")
    yield from scroll(w.findings_box, 0.6)
    yield 2000
    yield from click(w.nav["activity"])
    say("A Atividade registra tudo o que foi executado.")
    yield 3500
    yield from click(w.nav["home"])
    yield 1200
    shot("11-inicio")
    say("Para demonstrar sem uma aplicação real, baixe o Docker Compose de demo (botão à esquerda).")
    yield from point(next(buttons(w, c.tr.t("tb.demo"))))
    yield 4000
    say("Para parar, clique em “Parar monitoramento”. O seletor PT | EN troca o idioma.")
    yield from click(w.run_btn, 3500)
    say("Fim. O passo a passo completo está no README.")
    yield 4000


generator = script()


def step():
    try:
        w.after(next(generator), step)
    except StopIteration:
        w.quit()
    except Exception:
        import traceback
        traceback.print_exc()
        w.quit()
        os.environ["DEMO_FAILED"] = "1"


w.after(500, step)
w.mainloop()


def encode() -> None:
    raw, dest = work / "raw.mp4", ROOT / "docs" / "video" / "tutorial-pt.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    total = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                           "-of", "csv=p=0", str(raw)]))
    parts, cursor = [], 0.0
    for start, end in fast:
        if end - start < 6 or start < cursor:
            continue
        parts += [(cursor, start, 1.0), (start, end, max(4.0, (end - start) / 8))]
        cursor = end
    parts.append((cursor, total, 1.0))
    chains = [f"[0:v]trim={a:.2f}:{b:.2f},setpts=(PTS-STARTPTS)/{speed:.2f}[v{i}]"
              for i, (a, b, speed) in enumerate(parts)]
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(len(parts))) + \
        f"concat=n={len(parts)}:v=1:a=0,fps=12[v]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-filter_complex", graph, "-map", "[v]",
                    "-c:v", "libx264", "-crf", "28", "-preset", "slow", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(dest)], check=True)
    print("video:", dest, "raw seconds:", round(total), "parts:", [(round(a), round(b), round(s, 1)) for a, b, s in parts])


if recorder:
    recorder.communicate(b"q", timeout=60)
    if not os.environ.get("DEMO_FAILED"):
        encode()
print("messages sent:", len(received))
for message in received:
    print("-----\n" + message[:900])
os._exit(1 if os.environ.get("DEMO_FAILED") else 0)

"""Generates the illustrated Telegram tutorial slides (stylised mock-ups, NOT real screenshots).

Run:  python scripts/generate_tutorial_images.py
Output: src/telegram_notifier/resources/tutorial/slide{1..5}.png  (language-neutral on purpose)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent.parent / "src/telegram_notifier/resources/tutorial"
FONTS = Path(__import__("customtkinter").__file__).parent / "assets/fonts/Roboto"
W, H = 840, 440

BG, HEADER = "#0e1621", "#17212b"
BUBBLE_IN, BUBBLE_OUT = "#182533", "#2b5278"
BLUE, TEXT, MUTED = "#5eb5f7", "#f5f5f5", "#8b9aa8"
RED = "#ef4444"


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("Roboto-Medium.ttf" if bold else "Roboto-Regular.ttf")), size)


def canvas():
    img = Image.new("RGB", (W, H), BG)
    return img, ImageDraw.Draw(img)


def header(d, title, sub="bot"):
    d.rectangle((0, 0, W, 64), fill=HEADER)
    d.ellipse((20, 10, 64, 54), fill=BLUE)
    d.text((42, 32), title[1].upper() if title.startswith("@") else title[0].upper(), fill="white", font=font(22, True), anchor="mm")
    d.text((78, 20), title, fill=TEXT, font=font(20, True))
    d.text((78, 42), sub, fill=MUTED, font=font(14))


def bubble(d, x, y, text, out=False, w=None, color=None, size=18):
    f = font(size)
    lines = text.split("\n")
    tw = w or max(d.textlength(l, font=f) for l in lines) + 28
    h = len(lines) * (size + 7) + 18
    x0 = (W - 24 - tw) if out else x
    d.rounded_rectangle((x0, y, x0 + tw, y + h), 14, fill=color or (BUBBLE_OUT if out else BUBBLE_IN))
    for i, l in enumerate(lines):
        d.text((x0 + 14, y + 10 + i * (size + 7)), l, fill=TEXT, font=f)
    rect = (x0, y, x0 + tw, y + h)
    return y + h + 10, rect


def callout(d, box, label, n):
    """Red rounded highlight + numbered marker."""
    d.rounded_rectangle(box, 12, outline=RED, width=4)
    cx, cy = box[0] + 10, box[1] + 2
    d.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=RED)
    d.text((cx, cy), str(n), fill="white", font=font(18, True), anchor="mm")
    if label:
        d.text((box[0] + 10, box[3] + 8), label, fill=RED, font=font(16, True))


def slide1():
    img, d = canvas()
    d.rectangle((0, 0, W, 64), fill=HEADER)
    d.rounded_rectangle((60, 12, W - 60, 52), 20, fill="#242f3d")
    d.text((90, 32), "BotFather", fill=TEXT, font=font(20), anchor="lm")
    callout(d, (50, 6, W - 50, 58), "", 1)
    d.text((24, 96), "Global search", fill=BLUE, font=font(15, True))
    d.ellipse((24, 124, 84, 184), fill=BLUE)
    d.text((54, 154), "B", fill="white", font=font(30, True), anchor="mm")
    d.text((100, 132), "BotFather", fill=TEXT, font=font(22, True))
    d.ellipse((222, 138, 240, 156), fill=BLUE)
    d.line((226, 147, 230, 152, 237, 142), fill="white", width=2)
    d.text((100, 164), "@BotFather  ·  the official bot to create bots", fill=MUTED, font=font(16))
    callout(d, (14, 118, W - 14, 196), "", 2)
    d.text((24, 250), "1   Open Telegram and search for", fill=TEXT, font=font(20))
    d.text((24, 286), "2   Pick the one with the blue verified badge: @BotFather", fill=TEXT, font=font(20))
    return img


def pad(r, n=8):
    return (r[0] - n, r[1] - n, r[2] + n, r[3] + n)


def slide2():
    img, d = canvas()
    header(d, "BotFather", "bot")
    y, r1 = bubble(d, 24, 84, "/newbot", out=True)
    y, _ = bubble(d, 24, y, "Alright, a new bot. How are we going to call it?\nPlease choose a name for your bot.")
    y, r2 = bubble(d, 24, y, "My Notifier", out=True)
    y, _ = bubble(d, 24, y, "Now let's choose a username for your bot.\nIt must end in `bot`. Like this, for example: TetrisBot", size=17)
    y, r3 = bubble(d, 24, y, "my_notifier_bot", out=True)
    callout(d, pad(r1), "", 1)
    callout(d, pad(r2), "", 2)
    callout(d, pad(r3), "", 3)
    d.text((24, 400), "1 send /newbot    2 choose a display name    3 choose a username ending in bot", fill=TEXT, font=font(16))
    return img


def slide3():
    img, d = canvas()
    header(d, "BotFather", "bot")
    y, _ = bubble(d, 24, 84, "Done! Congratulations on your new bot.\nYou will find it at t.me/my_notifier_bot.", size=17)
    d.rounded_rectangle((24, y, 790, y + 128), 14, fill=BUBBLE_IN)
    d.text((40, y + 12), "Use this token to access the HTTP API:", fill=TEXT, font=font(17))
    d.text((40, y + 48), "1234567890:AAExam••••••••••••••••••••••••••••••", fill=BLUE, font=font(21, True))
    d.text((40, y + 90), "Keep your token secure and store it safely.", fill=MUTED, font=font(15))
    callout(d, (30, y + 40, 780, y + 84), "", 1)
    d.text((24, y + 150), "Tap the token to copy it, then paste it in the app.", fill=TEXT, font=font(20))
    return img


def slide4():
    img, d = canvas()
    header(d, "My Notifier", "bot")
    d.text((W // 2, 170), "What can this bot do?", fill=TEXT, font=font(22, True), anchor="mm")
    d.text((W // 2, 204), "This bot only talks after you press START", fill=MUTED, font=font(16), anchor="mm")
    d.rounded_rectangle((0, H - 70, W, H), 0, fill=HEADER)
    d.rounded_rectangle((W // 2 - 110, H - 56, W // 2 + 110, H - 14), 10, fill="#3390ec")
    d.text((W // 2, H - 35), "START", fill="white", font=font(20, True), anchor="mm")
    callout(d, (W // 2 - 124, H - 64, W // 2 + 124, H - 6), "", 1)
    d.text((24, 84), "Open your bot (t.me/<your_bot>) and press START", fill=TEXT, font=font(20))
    d.text((24, 116), "Without this the bot cannot message you.", fill=RED, font=font(18, True))
    return img


def slide5():
    img, d = canvas()
    d.rectangle((0, 0, W, H), fill="#111827")
    d.rounded_rectangle((40, 40, W - 40, H - 40), 16, fill="#1f2937", outline="#374151", width=2)
    d.text((70, 70), "Your chat ID", fill=TEXT, font=font(20, True))
    d.rounded_rectangle((70, 106, 360, 146), 8, fill="#2b3544", outline="#4b5563")
    d.text((86, 126), "6104728301", fill=TEXT, font=font(18), anchor="lm")
    d.rounded_rectangle((70, 176, 280, 220), 8, fill="#1f2937", outline="#4b5563")
    d.text((175, 198), "Detect my chat", fill=TEXT, font=font(17), anchor="mm")
    d.rounded_rectangle((296, 176, 540, 220), 8, fill="#1f2937", outline="#4b5563")
    d.text((418, 198), "Send test message", fill=TEXT, font=font(17), anchor="mm")
    callout(d, (62, 168, 288, 228), "", 1)
    callout(d, (288, 168, 548, 228), "", 2)
    d.text((70, 266), "1  Detect fills in your numeric chat ID", fill=TEXT, font=font(19))
    d.text((70, 300), "2  The test message should arrive in Telegram", fill=TEXT, font=font(19))
    d.text((70, 346), "OK  Test message sent. Check Telegram!", fill="#22c55e", font=font(18, True))
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for i, fn in enumerate((slide1, slide2, slide3, slide4, slide5), 1):
        fn().save(OUT / f"slide{i}.png", optimize=True)
        print("wrote", OUT / f"slide{i}.png")

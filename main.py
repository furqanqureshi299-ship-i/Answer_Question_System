import json
import os
import threading
import tkinter as tk
from tkinter import font as tkfont
from groq import Groq

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(BASE_DIR, "chat_history.json")

def load_env():
    path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip())

load_env()
API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()
FALLBACK_MODELS = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b"]

SYSTEM_PROMPT = """You are a helpful question-answer chatbot.
Answer the user's question directly in simple, easy words.
Keep most answers short (2-5 sentences), unless the user asks for detail.
If the user writes in Urdu script, reply in Urdu script.
If the user writes in Roman Urdu, reply in Roman Urdu.
If the user writes in English, reply in simple English.
Explain difficult topics step by step when asked.
Do not speak, generate audio, use a microphone, or mention voice features.
Do not add unrelated information or unnecessarily long introductions."""

BG = "#0b1220"
HEADER = "#111827"
PANEL = "#172033"
USER = "#1d4ed8"
BOT = "#263449"
WHITE = "#f1f5f9"
MUTED = "#9ca3af"

class Chatbot:
    def __init__(self, root):
        self.root = root
        self.root.title("Question Answer AI Chatbot")
        self.root.geometry("760x800")
        self.root.minsize(480, 560)
        self.root.configure(bg=BG)
        self.history = self.load_history()
        self.busy = False

        fonts = set(tkfont.families(root))
        family = next((x for x in ("Segoe UI", "Arial", "Tahoma") if x in fonts), "Arial")
        self.message_font = tkfont.Font(family=family, size=12)
        self.small_font = tkfont.Font(family=family, size=9)
        self.title_font = tkfont.Font(family=family, size=15, weight="bold")

        header = tk.Frame(root, bg=HEADER, padx=16, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="Question Answer AI", bg=HEADER, fg=WHITE,
                 font=self.title_font).pack(side="left")
        tk.Button(header, text="Delete Chat", command=self.clear_history,
                  bg="#475569", fg="white", relief="flat", padx=12,
                  pady=6, cursor="hand2").pack(side="right")

        tk.Label(root, text="Ask anything • Simple answers • Urdu / Roman Urdu / English",
                 bg=BG, fg=MUTED, font=self.small_font).pack(anchor="w", padx=18, pady=(10, 4))

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        scrollbar = tk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.messages_frame = tk.Frame(self.canvas, bg=BG)
        self.window = self.canvas.create_window((0, 0), window=self.messages_frame, anchor="nw")
        self.messages_frame.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.window, width=e.width))
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta/120), "units"))

        bottom = tk.Frame(root, bg=HEADER, padx=12, pady=12)
        bottom.pack(fill="x", side="bottom")
        self.entry = tk.Entry(bottom, font=self.message_font, bg=PANEL, fg=WHITE,
                              insertbackground=WHITE, relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=11, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send())
        self.send_button = tk.Button(bottom, text="Send", command=self.send,
                                     bg="#2563eb", fg="white", relief="flat",
                                     padx=18, pady=8, cursor="hand2")
        self.send_button.pack(side="right")
        self.status = tk.Label(root, text="Ready", bg=BG, fg=MUTED, anchor="w",
                               font=self.small_font)
        self.status.pack(fill="x", padx=18, pady=(0, 8))

        if self.history:
            for item in self.history:
                if item.get("role") in ("user", "assistant"):
                    self.add_bubble(item["role"], item.get("content", ""))
        else:
            self.add_bubble("assistant", "Hello! Apna sawal likhein. Main simple words mein jawab dunga.")
        self.entry.focus_set()

    def load_history(self):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def save_history(self):
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)

    def add_bubble(self, role, text):
        row = tk.Frame(self.messages_frame, bg=BG)
        row.pack(fill="x", padx=8, pady=6)
        is_user = role == "user"
        bubble = tk.Label(row, text=text, bg=USER if is_user else BOT, fg=WHITE,
                          font=self.message_font, justify="left", anchor="w",
                          wraplength=560, padx=14, pady=10)
        bubble.pack(side="right" if is_user else "left")
        self.root.update_idletasks()
        self.canvas.yview_moveto(1.0)

    def send(self):
        question = self.entry.get().strip()
        if not question or self.busy:
            return
        self.entry.delete(0, "end")
        self.add_bubble("user", question)
        self.history.append({"role": "user", "content": question})
        self.save_history()
        self.busy = True
        self.send_button.config(state="disabled")
        self.status.config(text="Thinking...")
        self.add_bubble("assistant", "Soch raha hoon...")

        def worker():
            try:
                if not API_KEY or API_KEY == "your_groq_api_key_here":
                    raise RuntimeError("Groq API key set nahi hai. .env file mein apni API key paste karein.")
                context = self.history[-12:]
                client = Groq(api_key=API_KEY, timeout=45.0, max_retries=1)
                answer = None
                last_error = None
                for model in dict.fromkeys([MODEL] + FALLBACK_MODELS):
                    try:
                        result = client.chat.completions.create(
                            model=model,
                            messages=[{"role": "system", "content": SYSTEM_PROMPT}] + context,
                            max_tokens=700,
                            temperature=0.5,
                        )
                        answer = (result.choices[0].message.content or "").strip()
                        if not answer:
                            answer = "Maazrat, is sawal ka jawab nahi mila. Dobara try karein."
                        break
                    except Exception as exc:
                        last_error = exc
                        msg = str(exc).lower()
                        if not any(term in msg for term in ("model", "not found", "decommission", "unsupported")):
                            raise
                if answer is None:
                    raise RuntimeError(f"Configured Groq model available nahi. Last error: {last_error}")
                self.history.append({"role": "assistant", "content": answer})
                self.save_history()
                self.root.after(0, lambda a=answer: self.finish_answer(a))
            except Exception as exc:
                self.root.after(0, lambda err=str(exc): self.finish_answer("Error: " + err))
        threading.Thread(target=worker, daemon=True).start()

    def finish_answer(self, answer):
        # Remove the temporary "thinking" bubble before showing the real answer.
        children = self.messages_frame.winfo_children()
        if children:
            children[-1].destroy()
        self.add_bubble("assistant", answer)
        self.busy = False
        self.send_button.config(state="normal")
        self.status.config(text="Ready")
        self.entry.focus_set()

    def clear_history(self):
        self.history = []
        self.save_history()
        for child in self.messages_frame.winfo_children():
            child.destroy()
        self.add_bubble("assistant", "Chat history clear ho gayi. Naya sawal poochhein.")

if __name__ == "__main__":
    root = tk.Tk()
    app = Chatbot(root)
    root.mainloop()

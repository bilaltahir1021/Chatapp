import socket
import threading
import json
import struct
import base64
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import ttkbootstrap as tb
from ttkbootstrap.constants import *

HOST = "127.0.0.1"
PORT = 5000


def send_packet(sock, data):
    raw = json.dumps(data).encode("utf-8")
    sock.sendall(struct.pack(">I", len(raw)) + raw)


def recv_packet(sock):
    size_data = sock.recv(4)
    if not size_data:
        return None

    size = struct.unpack(">I", size_data)[0]
    data = b""

    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            return None
        data += chunk

    return json.loads(data.decode("utf-8"))


class ChatClient:
    def __init__(self, root):
        self.root = root
        self.root.title("Private Chat")
        self.root.geometry("950x650")

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((HOST, PORT))

        self.username = None
        self.selected_user = None

        self.chat_history = {}
        self.images = []

        self.login_screen()

    def clear(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def login_screen(self):
        self.clear()

        container = tb.Frame(self.root, padding=40)
        container.pack(expand=True)

        tb.Label(
            container,
            text="Private Chat App",
            font=("Segoe UI", 26, "bold"),
            bootstyle="primary"
        ).pack(pady=20)

        tb.Label(container, text="Username").pack(anchor="w")
        self.user_entry = tb.Entry(container, width=35)
        self.user_entry.pack(pady=8)

        tb.Label(container, text="Password").pack(anchor="w")
        self.pass_entry = tb.Entry(container, width=35, show="*")
        self.pass_entry.pack(pady=8)

        tb.Button(
            container,
            text="Login",
            width=25,
            bootstyle="success",
            command=self.login
        ).pack(pady=12)

        tb.Button(
            container,
            text="Create Account",
            width=25,
            bootstyle="secondary",
            command=self.signup
        ).pack()

    def login(self):
        username = self.user_entry.get().strip()
        password = self.pass_entry.get().strip()

        if not username or not password:
            messagebox.showerror("Error", "Enter username and password")
            return

        send_packet(self.sock, {
            "action": "login",
            "username": username,
            "password": password
        })

        response = recv_packet(self.sock)

        if response["type"] == "system":
            self.username = username
            self.chat_screen()
            threading.Thread(target=self.receive_messages, daemon=True).start()
        else:
            messagebox.showerror("Error", response["message"])

    def signup(self):
        username = self.user_entry.get().strip()
        password = self.pass_entry.get().strip()

        if not username or not password:
            messagebox.showerror("Error", "Enter username and password")
            return

        send_packet(self.sock, {
            "action": "signup",
            "username": username,
            "password": password
        })

        response = recv_packet(self.sock)

        if response["type"] == "system":
            messagebox.showinfo("Success", response["message"])
        else:
            messagebox.showerror("Error", response["message"])

    def chat_screen(self):
        self.clear()

        main = tb.Frame(self.root)
        main.pack(fill=BOTH, expand=True)

        sidebar = tb.Frame(main, padding=10, bootstyle="secondary")
        sidebar.pack(side=LEFT, fill=Y)

        tb.Label(
            sidebar,
            text=f"{self.username}",
            font=("Segoe UI", 16, "bold"),
            bootstyle="inverse-secondary"
        ).pack(pady=(5, 15))

        tb.Label(
            sidebar,
            text="All Users",
            font=("Segoe UI", 11, "bold"),
            bootstyle="inverse-secondary"
        ).pack(anchor="w")

        self.user_listbox = tk.Listbox(
            sidebar,
            width=24,
            font=("Segoe UI", 11),
            borderwidth=0,
            highlightthickness=0,
            activestyle="none"
        )
        self.user_listbox.pack(fill=Y, expand=True, pady=10)
        self.user_listbox.bind("<<ListboxSelect>>", self.select_user)

        right = tb.Frame(main, padding=10)
        right.pack(side=RIGHT, fill=BOTH, expand=True)

        self.header = tb.Label(
            right,
            text="Select a user to start chatting",
            font=("Segoe UI", 17, "bold"),
            bootstyle="primary"
        )
        self.header.pack(anchor="w", pady=(0, 10))

        self.chat_outer = tb.Frame(right, bootstyle="light")
        self.chat_outer.pack(fill=BOTH, expand=True)

        self.canvas = tk.Canvas(
            self.chat_outer,
            bg="#f7f7f7",
            highlightthickness=0
        )
        self.scrollbar = tb.Scrollbar(
            self.chat_outer,
            orient=VERTICAL,
            command=self.canvas.yview
        )

        self.messages_frame = tk.Frame(self.canvas, bg="#f7f7f7")

        self.messages_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.canvas_window = self.canvas.create_window(
            (0, 0),
            window=self.messages_frame,
            anchor="nw"
        )

        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_window, width=e.width)
        )

        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side=LEFT, fill=BOTH, expand=True)
        self.scrollbar.pack(side=RIGHT, fill=Y)

        bottom = tb.Frame(right, padding=(0, 10, 0, 0))
        bottom.pack(fill=X)

        self.message_entry = tb.Entry(bottom, font=("Segoe UI", 11))
        self.message_entry.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
        self.message_entry.bind("<Return>", lambda e: self.send_message())

        tb.Button(
            bottom,
            text="Send",
            bootstyle="success",
            command=self.send_message
        ).pack(side=LEFT, padx=4)

        tb.Button(
            bottom,
            text="Image",
            bootstyle="info",
            command=self.send_image
        ).pack(side=LEFT, padx=4)

    def select_user(self, event):
        selection = self.user_listbox.curselection()

        if not selection:
            return

        self.selected_user = self.user_listbox.get(selection[0])
        self.header.config(text=f"Chat with {self.selected_user}")

        if self.selected_user not in self.chat_history:
            self.chat_history[self.selected_user] = []

        self.redraw_chat()

    def update_user_list(self, users):
        current = self.selected_user

        self.user_listbox.delete(0, END)

        for user in users:
            if user != self.username:
                self.user_listbox.insert(END, user)

        if current:
            all_users = self.user_listbox.get(0, END)
            if current in all_users:
                index = all_users.index(current)
                self.user_listbox.selection_set(index)

    def get_chat_partner(self, sender, receiver):
        if sender == self.username:
            return receiver
        return sender

    def save_message(self, partner, item):
        if partner not in self.chat_history:
            self.chat_history[partner] = []

        self.chat_history[partner].append(item)

    def redraw_chat(self):
        for widget in self.messages_frame.winfo_children():
            widget.destroy()

        if not self.selected_user:
            return

        for item in self.chat_history.get(self.selected_user, []):
            if item["kind"] == "text":
                self.create_text_bubble(
                    sender=item["sender"],
                    message=item["message"],
                    is_me=item["is_me"]
                )

            elif item["kind"] == "image":
                self.create_image_bubble(
                    sender=item["sender"],
                    filename=item["filename"],
                    image_data=item["image"],
                    is_me=item["is_me"]
                )

        self.root.after(100, self.scroll_to_bottom)

    def create_text_bubble(self, sender, message, is_me):
        row = tk.Frame(self.messages_frame, bg="#f7f7f7")
        row.pack(fill=X, padx=12, pady=6)

        side = RIGHT if is_me else LEFT
        color = "#d1f7c4" if is_me else "#ffffff"

        bubble = tk.Label(
            row,
            text=f"{sender}\n{message}",
            bg=color,
            fg="#111111",
            font=("Segoe UI", 11),
            justify=LEFT,
            wraplength=420,
            padx=14,
            pady=9
        )
        bubble.pack(side=side)

    def create_image_bubble(self, sender, filename, image_data, is_me):
        os.makedirs("received_images", exist_ok=True)

        raw = base64.b64decode(image_data)
        path = os.path.join("received_images", filename)

        with open(path, "wb") as f:
            f.write(raw)

        img = Image.open(path)
        img.thumbnail((240, 240))

        photo = ImageTk.PhotoImage(img)
        self.images.append(photo)

        row = tk.Frame(self.messages_frame, bg="#f7f7f7")
        row.pack(fill=X, padx=12, pady=6)

        side = RIGHT if is_me else LEFT
        color = "#d1f7c4" if is_me else "#ffffff"

        bubble = tk.Frame(row, bg=color, padx=12, pady=8)
        bubble.pack(side=side)

        tk.Label(
            bubble,
            text=f"{sender} sent image",
            bg=color,
            fg="#111111",
            font=("Segoe UI", 10, "bold")
        ).pack(anchor="w")

        tk.Label(bubble, image=photo, bg=color).pack(pady=4)

    def add_incoming_or_sent_message(self, data):
        sender = data["from"]
        receiver = data["to"]
        message = data["message"]

        partner = self.get_chat_partner(sender, receiver)
        is_me = sender == self.username

        item = {
            "kind": "text",
            "sender": "You" if is_me else sender,
            "message": message,
            "is_me": is_me
        }

        self.save_message(partner, item)

        if self.selected_user == partner:
            self.redraw_chat()

    def add_incoming_or_sent_image(self, data):
        sender = data["from"]
        receiver = data["to"]
        filename = data["filename"]
        image_data = data["image"]

        partner = self.get_chat_partner(sender, receiver)
        is_me = sender == self.username

        item = {
            "kind": "image",
            "sender": "You" if is_me else sender,
            "filename": filename,
            "image": image_data,
            "is_me": is_me
        }

        self.save_message(partner, item)

        if self.selected_user == partner:
            self.redraw_chat()

    def send_message(self):
        if not self.selected_user:
            messagebox.showwarning("Select User", "Select a user first")
            return

        msg = self.message_entry.get().strip()

        if not msg:
            return

        send_packet(self.sock, {
            "action": "private_message",
            "to": self.selected_user,
            "message": msg
        })

        self.message_entry.delete(0, END)

    def send_image(self):
        if not self.selected_user:
            messagebox.showwarning("Select User", "Select a user first")
            return

        path = filedialog.askopenfilename(
            filetypes=[
                ("Images", "*.png *.jpg *.jpeg *.gif *.bmp")
            ]
        )

        if not path:
            return

        with open(path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")

        send_packet(self.sock, {
            "action": "private_image",
            "to": self.selected_user,
            "filename": os.path.basename(path),
            "image": encoded
        })

    def scroll_to_bottom(self):
        self.canvas.update_idletasks()
        self.canvas.yview_moveto(1.0)

    def receive_messages(self):
        while True:
            try:
                data = recv_packet(self.sock)

                if not data:
                    break

                msg_type = data.get("type")

                if msg_type == "users":
                    self.root.after(0, self.update_user_list, data["users"])

                elif msg_type == "private_message":
                    self.root.after(0, self.add_incoming_or_sent_message, data)

                elif msg_type == "private_image":
                    self.root.after(0, self.add_incoming_or_sent_image, data)

                elif msg_type == "error":
                    messagebox.showerror("Error", data["message"])

            except Exception as e:
                print("Receive error:", e)
                break


if __name__ == "__main__":
    app = tb.Window(themename="flatly")
    ChatClient(app)
    app.mainloop()

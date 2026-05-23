import socket
import threading
import sqlite3
import json
import struct

HOST = "127.0.0.1"
PORT = 5000

clients = {}
lock = threading.Lock()

db = sqlite3.connect("users.db", check_same_thread=False)
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    password TEXT NOT NULL
)
""")
db.commit()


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


def get_all_users():
    cur.execute("SELECT username FROM users ORDER BY username")
    return [row[0] for row in cur.fetchall()]


def broadcast_user_list():
    users = get_all_users()

    with lock:
        for sock in clients.values():
            try:
                send_packet(sock, {
                    "type": "users",
                    "users": users
                })
            except:
                pass


def handle_client(sock, addr):
    username = None

    try:
        while True:
            data = recv_packet(sock)
            if not data:
                break

            action = data.get("action")

            if action == "signup":
                user = data["username"]
                pwd = data["password"]

                try:
                    cur.execute("INSERT INTO users VALUES (?, ?)", (user, pwd))
                    db.commit()

                    send_packet(sock, {
                        "type": "system",
                        "message": "Signup successful"
                    })

                    broadcast_user_list()

                except sqlite3.IntegrityError:
                    send_packet(sock, {
                        "type": "error",
                        "message": "Username already exists"
                    })

            elif action == "login":
                user = data["username"]
                pwd = data["password"]

                cur.execute(
                    "SELECT * FROM users WHERE username=? AND password=?",
                    (user, pwd)
                )
                result = cur.fetchone()

                if result:
                    username = user

                    with lock:
                        clients[username] = sock

                    send_packet(sock, {
                        "type": "system",
                        "message": "Login successful"
                    })

                    send_packet(sock, {
                        "type": "users",
                        "users": get_all_users()
                    })

                    broadcast_user_list()

                else:
                    send_packet(sock, {
                        "type": "error",
                        "message": "Invalid username or password"
                    })

            elif action == "private_message":
                if username:
                    receiver = data["to"]
                    message = data["message"]

                    payload = {
                        "type": "private_message",
                        "from": username,
                        "to": receiver,
                        "message": message
                    }

                    with lock:
                        receiver_sock = clients.get(receiver)
                        sender_sock = clients.get(username)

                    if receiver_sock:
                        send_packet(receiver_sock, payload)

                    if sender_sock:
                        send_packet(sender_sock, payload)

            elif action == "private_image":
                if username:
                    receiver = data["to"]

                    payload = {
                        "type": "private_image",
                        "from": username,
                        "to": receiver,
                        "filename": data["filename"],
                        "image": data["image"]
                    }

                    with lock:
                        receiver_sock = clients.get(receiver)
                        sender_sock = clients.get(username)

                    if receiver_sock:
                        send_packet(receiver_sock, payload)

                    if sender_sock:
                        send_packet(sender_sock, payload)

    except Exception as e:
        print("Client error:", e)

    finally:
        if username:
            with lock:
                clients.pop(username, None)

            broadcast_user_list()

        sock.close()


def start_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind((HOST, PORT))
    server.listen()

    print(f"Server running on {HOST}:{PORT}")

    while True:
        sock, addr = server.accept()
        threading.Thread(
            target=handle_client,
            args=(sock, addr),
            daemon=True
        ).start()


if __name__ == "__main__":
    start_server()

"""
======================================================
  HOTSPOT BROADCAST & CHAT SERVER
  Run this on the device that is sharing the hotspot.
======================================================

Two channels:
  [1] BROADCAST  — Only the server/admin sends messages to everyone.
  [2] GROUP CHAT — Any connected client can send a message to everyone.

Usage:
  python server.py
"""

import socket
import threading
import json
import datetime
import sys

# ── Configuration ──────────────────────────────────────────────────────────────
HOST = "0.0.0.0"          # Listen on all network interfaces
BROADCAST_PORT = 5000     # Port for broadcast channel  (server → clients)
CHAT_PORT      = 5001     # Port for group chat channel (clients ↔ everyone)
ENCODING       = "utf-8"
# ───────────────────────────────────────────────────────────────────────────────

# Shared state
broadcast_clients: list[socket.socket] = []   # sockets on broadcast channel
chat_clients: dict[socket.socket, str] = {}   # socket → username on chat channel

broadcast_history: list[dict] = []            # history of broadcast messages
chat_history:      list[dict] = []            # history of chat messages

lock = threading.Lock()   # protects the shared lists above


# ── Helpers ────────────────────────────────────────────────────────────────────

def now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def make_packet(msg_type: str, sender: str, text: str, history: list | None = None) -> bytes:
    """Serialise a message into a JSON line (newline-terminated)."""
    packet = {
        "type":    msg_type,   # "broadcast" | "chat" | "history" | "info"
        "sender":  sender,
        "text":    text,
        "time":    now(),
        "history": history or [],
    }
    return (json.dumps(packet) + "\n").encode(ENCODING)


def send_safe(sock: socket.socket, data: bytes) -> bool:
    """Send bytes to a socket; return False if the socket is dead."""
    try:
        sock.sendall(data)
        return True
    except OSError:
        return False


# ── Broadcast channel ──────────────────────────────────────────────────────────

def broadcast_to_all(text: str, sender: str = "SERVER"):
    """Record a broadcast message and push it to every broadcast client."""
    entry = {"sender": sender, "text": text, "time": now()}
    with lock:
        broadcast_history.append(entry)
        snapshot = list(broadcast_clients)

    packet = make_packet("broadcast", sender, text)
    dead = []
    for sock in snapshot:
        if not send_safe(sock, packet):
            dead.append(sock)

    # Clean up dead sockets
    with lock:
        for sock in dead:
            broadcast_clients.remove(sock)

    print(f"  [BROADCAST → {len(snapshot) - len(dead)} client(s)]  {text}")


def handle_broadcast_client(conn: socket.socket, addr):
    """
    A broadcast client only *receives*.
    On connect: send the full message history, then keep the connection open.
    """
    print(f"[BROADCAST] New client connected: {addr}")

    # Send history first
    with lock:
        history_copy = list(broadcast_history)

    history_packet = make_packet("history", "SERVER", "Message history", history=history_copy)
    send_safe(conn, history_packet)

    with lock:
        broadcast_clients.append(conn)

    # Keep socket alive — client only listens, nothing to read
    try:
        while True:
            data = conn.recv(1)   # just detect disconnects
            if not data:
                break
    except OSError:
        pass
    finally:
        with lock:
            if conn in broadcast_clients:
                broadcast_clients.remove(conn)
        conn.close()
        print(f"[BROADCAST] Client disconnected: {addr}")


def broadcast_server_thread():
    """Accept incoming broadcast-channel connections."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, BROADCAST_PORT))
    srv.listen()
    print(f"[BROADCAST] Listening on port {BROADCAST_PORT} …")
    while True:
        conn, addr = srv.accept()
        t = threading.Thread(target=handle_broadcast_client, args=(conn, addr), daemon=True)
        t.start()


# ── Chat channel ───────────────────────────────────────────────────────────────

def chat_push_all(text: str, sender: str, exclude: socket.socket | None = None):
    """Relay a chat message to every chat client (optionally skip the sender)."""
    packet = make_packet("chat", sender, text)
    with lock:
        snapshot = dict(chat_clients)

    dead = []
    for sock in snapshot:
        if sock is exclude:
            continue
        if not send_safe(sock, packet):
            dead.append(sock)

    with lock:
        for sock in dead:
            chat_clients.pop(sock, None)


def handle_chat_client(conn: socket.socket, addr):
    """
    Each chat client:
      1. Sends its username as the first line.
      2. Receives the full chat history.
      3. Can then send messages; server relays them to everyone.
    """
    try:
        # ── Step 1: receive username ──────────────────────────────────────────
        raw = b""
        while b"\n" not in raw:
            chunk = conn.recv(256)
            if not chunk:
                conn.close()
                return
            raw += chunk

        username = raw.strip().decode(ENCODING) or f"User@{addr[0]}"
        username = username[:30]   # cap length

        print(f"[CHAT] '{username}' joined from {addr}")

        # ── Step 2: send history ──────────────────────────────────────────────
        with lock:
            history_copy = list(chat_history)

        history_packet = make_packet("history", "SERVER", "Chat history", history=history_copy)
        send_safe(conn, history_packet)

        # ── Step 3: register & announce ──────────────────────────────────────
        with lock:
            chat_clients[conn] = username

        join_msg = f"{username} joined the chat."
        entry = {"sender": "SERVER", "text": join_msg, "time": now()}
        with lock:
            chat_history.append(entry)
        chat_push_all(join_msg, "SERVER")

        # ── Step 4: relay incoming messages ──────────────────────────────────
        buffer = b""
        while True:
            chunk = conn.recv(1024)
            if not chunk:
                break
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                text = line.decode(ENCODING).strip()
                if not text:
                    continue

                entry = {"sender": username, "text": text, "time": now()}
                with lock:
                    chat_history.append(entry)

                print(f"  [CHAT] {username}: {text}")
                chat_push_all(text, username, exclude=conn)

    except OSError:
        pass
    finally:
        username = chat_clients.pop(conn, f"User@{addr[0]}")
        conn.close()

        leave_msg = f"{username} left the chat."
        entry = {"sender": "SERVER", "text": leave_msg, "time": now()}
        with lock:
            chat_history.append(entry)
        chat_push_all(leave_msg, "SERVER")
        print(f"[CHAT] '{username}' disconnected.")


def chat_server_thread():
    """Accept incoming chat-channel connections."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, CHAT_PORT))
    srv.listen()
    print(f"[CHAT]      Listening on port {CHAT_PORT} …")
    while True:
        conn, addr = srv.accept()
        t = threading.Thread(target=handle_chat_client, args=(conn, addr), daemon=True)
        t.start()


# ── Server admin console ───────────────────────────────────────────────────────

def admin_console():
    """
    Interactive console for the server operator.
    Commands:
      b <message>   — send a broadcast
      c <message>   — send a chat message as SERVER
      list          — show connected clients
      history       — print message histories
      quit          — exit
    """
    print("\n" + "="*54)
    print("  SERVER CONSOLE — type 'help' for commands")
    print("="*54)

    while True:
        try:
            line = input("server> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nShutting down server.")
            sys.exit(0)

        if not line:
            continue

        cmd, _, rest = line.partition(" ")
        cmd = cmd.lower()

        if cmd == "help":
            print(
                "\nCommands:\n"
                "  b <msg>   Broadcast message to all listeners\n"
                "  c <msg>   Send a chat message as SERVER\n"
                "  list      Show connected clients\n"
                "  history   Print message histories\n"
                "  quit      Shut down the server\n"
            )

        elif cmd == "b":
            if rest:
                broadcast_to_all(rest)
            else:
                print("  Usage: b <message>")

        elif cmd == "c":
            if rest:
                entry = {"sender": "SERVER", "text": rest, "time": now()}
                with lock:
                    chat_history.append(entry)
                chat_push_all(rest, "SERVER")
                print(f"  [CHAT → all] {rest}")
            else:
                print("  Usage: c <message>")

        elif cmd == "list":
            with lock:
                bc = len(broadcast_clients)
                chat = list(chat_clients.values())
            print(f"  Broadcast listeners : {bc}")
            print(f"  Chat members ({len(chat)}): {', '.join(chat) if chat else '(none)'}")

        elif cmd == "history":
            print("\n── Broadcast History ─────────────────────────")
            with lock:
                bh = list(broadcast_history)
            for m in bh:
                print(f"  [{m['time']}] {m['sender']}: {m['text']}")
            print("\n── Chat History ──────────────────────────────")
            with lock:
                ch = list(chat_history)
            for m in ch:
                print(f"  [{m['time']}] {m['sender']}: {m['text']}")
            print()

        elif cmd in ("quit", "exit"):
            print("Shutting down.")
            sys.exit(0)

        else:
            print(f"  Unknown command '{cmd}'. Type 'help' for commands.")


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "="*54)
    print("  HOTSPOT BROADCAST & CHAT SERVER")
    print("="*54)

    # Find and display the machine's LAN IP so clients know what to connect to
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        lan_ip = probe.getsockname()[0]
        probe.close()
    except Exception:
        lan_ip = "127.0.0.1"

    print(f"\n  Your LAN / Hotspot IP : {lan_ip}")
    print(f"  Broadcast port        : {BROADCAST_PORT}")
    print(f"  Chat port             : {CHAT_PORT}")
    print(f"\n  Tell clients to use IP: {lan_ip}\n")

    # Start both servers in background threads
    threading.Thread(target=broadcast_server_thread, daemon=True).start()
    threading.Thread(target=chat_server_thread,      daemon=True).start()

    # Run the admin console on the main thread
    admin_console()

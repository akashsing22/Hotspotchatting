"""
======================================================
  HOTSPOT BROADCAST & CHAT CLIENT
  Run this on every device connected to the hotspot.
======================================================

Usage:
  python client.py
  python client.py 192.168.x.x        (pass IP as argument)

Choose a channel when prompted:
  [1] BROADCAST  — Receive server announcements (read-only)
  [2] GROUP CHAT — Send and receive messages with everyone
"""

import socket
import threading
import json
import sys
import os

# ── Configuration ──────────────────────────────────────────────────────────────
DEFAULT_IP     = "192.168.43.1"   # typical Android hotspot gateway — change if needed
BROADCAST_PORT = 5000
CHAT_PORT      = 5001
ENCODING       = "utf-8"
# ───────────────────────────────────────────────────────────────────────────────


def clear_line():
    """Erase the current terminal line (so the input prompt doesn't stack)."""
    print("\r" + " " * 60 + "\r", end="", flush=True)


def fmt(msg: dict) -> str:
    """Format a message dict for display."""
    return f"[{msg.get('time', '??:??:??')}] {msg.get('sender', '?')}: {msg.get('text', '')}"


# ── Receive loop (shared by both channels) ────────────────────────────────────

def receive_loop(sock: socket.socket, label: str, input_prompt: str | None = None):
    """
    Read newline-delimited JSON packets from the server and print them.
    `input_prompt` is reprinted after each message so the user's input line
    is not lost.
    """
    buffer = b""
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                print(f"\n[{label}] Server closed the connection.")
                os._exit(0)
            buffer += chunk

            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                try:
                    packet = json.loads(line.decode(ENCODING))
                except json.JSONDecodeError:
                    continue

                msg_type = packet.get("type")

                if msg_type == "history":
                    history = packet.get("history", [])
                    if history:
                        clear_line()
                        print(f"\n── {label} History ({'─'*30})")
                        for m in history:
                            print(" ", fmt(m))
                        print(f"── End of History {'─'*35}\n")
                    else:
                        print(f"[{label}] No previous messages.\n")

                elif msg_type in ("broadcast", "chat", "info"):
                    clear_line()
                    print(fmt(packet))

                if input_prompt:
                    print(input_prompt, end="", flush=True)

    except OSError:
        print(f"\n[{label}] Disconnected.")
        os._exit(0)


# ── Broadcast channel ─────────────────────────────────────────────────────────

def run_broadcast(server_ip: str):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((server_ip, BROADCAST_PORT))
    except ConnectionRefusedError:
        print(f"  ERROR: Cannot connect to {server_ip}:{BROADCAST_PORT}")
        print("  Make sure the server is running and you are on the same network.")
        return

    print(f"\n  Connected to BROADCAST channel on {server_ip}:{BROADCAST_PORT}")
    print("  You will receive server announcements here (read-only).\n")

    # Just receive — nothing to send
    receive_loop(sock, "BROADCAST")


# ── Group chat channel ────────────────────────────────────────────────────────

def run_chat(server_ip: str):
    username = input("  Enter your name: ").strip()
    if not username:
        username = f"User_{os.getpid() % 1000}"

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((server_ip, CHAT_PORT))
    except ConnectionRefusedError:
        print(f"  ERROR: Cannot connect to {server_ip}:{CHAT_PORT}")
        print("  Make sure the server is running and you are on the same network.")
        return

    # Send username as the very first line
    sock.sendall((username + "\n").encode(ENCODING))

    print(f"\n  Connected to CHAT channel as '{username}'.")
    print("  Type messages and press Enter. Type 'quit' to leave.\n")

    prompt = f"{username}> "

    # Start background thread for receiving
    t = threading.Thread(
        target=receive_loop,
        args=(sock, "CHAT", prompt),
        daemon=True,
    )
    t.start()

    # Main thread handles sending
    try:
        while True:
            text = input(prompt).strip()
            if not text:
                continue
            if text.lower() in ("quit", "exit"):
                print("  Leaving chat …")
                break
            sock.sendall((text + "\n").encode(ENCODING))
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        sock.close()


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "="*54)
    print("  HOTSPOT CLIENT")
    print("="*54)

    # Accept server IP from command line or prompt
    if len(sys.argv) > 1:
        server_ip = sys.argv[1]
    else:
        server_ip = input(f"\n  Server IP [{DEFAULT_IP}]: ").strip() or DEFAULT_IP

    print(f"\n  Server: {server_ip}")
    print("\n  Choose a channel:")
    print("    [1] BROADCAST  — Receive server announcements (read-only)")
    print("    [2] GROUP CHAT — Send & receive messages with everyone")

    choice = input("\n  Enter 1 or 2: ").strip()

    if choice == "1":
        run_broadcast(server_ip)
    elif choice == "2":
        run_chat(server_ip)
    else:
        print("  Invalid choice. Please enter 1 or 2.")

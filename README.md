# Hotspot Broadcast & Chat — Python

A **zero-dependency** Python project for broadcasting messages and group chatting across devices connected to one shared hotspot.

---

## How It Works

```
[ SERVER DEVICE ]  ←── hosts the hotspot
      │
      ├─── Port 5000 (BROADCAST)  → server pushes announcements to all clients
      └─── Port 5001 (CHAT)       ↔ any client can send; everyone receives
```

- **Broadcast channel** — only the server/admin types messages; all clients receive them.
- **Chat channel** — any client can type; the server relays to every other client.
- **History** — both channels store all past messages. New clients get the full history on connect.
- **No libraries needed** — uses only Python's built-in `socket`, `threading`, and `json`.

---

## Requirements

- Python 3.10 or newer  
- All devices on the **same network** (hotspot or Wi-Fi)

---

## Setup — Step by Step

### 1. Enable the hotspot on the main device

- **Android** → Settings → Network → Hotspot  
- **Windows** → Settings → Network → Mobile Hotspot  
- **macOS** → System Preferences → Sharing → Internet Sharing

### 2. Run the server on the hotspot device

```bash
python server.py
```

The server will print its **LAN / Hotspot IP** — share this with everyone, e.g. `192.168.43.1`.

### 3. Connect every other device (clients)

Copy **`client.py`** to each device (USB, email, or any method), then run:

```bash
python client.py
# or pass the IP directly:
python client.py 192.168.43.1
```

Each client:
1. Enters the server's IP
2. Picks a channel (Broadcast or Chat)
3. If Chat — enters a display name

---

## Server Commands

When `server.py` is running, type commands in its console:

| Command | What it does |
|---|---|
| `b Hello everyone!` | Broadcast a message to all listeners |
| `c Server message` | Send a message in the group chat as SERVER |
| `list` | Show how many clients are connected |
| `history` | Print full message history for both channels |
| `help` | Show command reference |
| `quit` | Shut down the server |

---

## File Structure

```
hotspot_chat/
├── server.py   ← Run on the hotspot device (admin)
├── client.py   ← Run on every other device (clients)
└── README.md
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ConnectionRefusedError` | Make sure `server.py` is running before clients connect |
| Can't reach the server | Confirm all devices are on the **same hotspot** |
| Wrong IP | Re-run `server.py` and read the printed IP |
| Windows Firewall blocks | Allow Python through Windows Defender Firewall for private networks |
| macOS firewall blocks | System Preferences → Security → Firewall → Allow Python |

---

## Ports Used

| Port | Channel |
|---|---|
| `5000` | Broadcast (server → clients) |
| `5001` | Group Chat (bidirectional) |

These can be changed at the top of `server.py` and `client.py`.

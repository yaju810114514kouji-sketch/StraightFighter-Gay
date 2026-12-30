"""StraightFighter オンライン中継サーバー（Python標準ライブラリのみ・無料）。

通常は不要です。ゲームの ONLINE → 部屋を作る HOST で、ゲーム内に同じサーバーが立ちます。
このファイルは、無料クラウド等にサーバーを置きたいとき用です。その場合、両者とも
ゲームの ONLINE → 部屋に入る JOIN で、このサーバーのIPアドレスを指定してください。

Usage:
    py server.py                 # listen on 0.0.0.0:8765
    py server.py --port 8765

Protocol: one JSON object per line (UTF-8).
  client -> {"type":"hello","room":"ABC123","name":"P1"}
  server -> {"type":"welcome","player":1,"room":"ABC123"}
  server -> {"type":"start","player":1}          (when both players joined)
  client -> {"type":"state", ...} / {"type":"input", ...}
  server forwards those messages to the opponent, adding "from": player.
"""
import argparse
import json
import socket
import threading

MAX_LINE = 65536
rooms = {}          # room_code -> {player_no: conn}
rooms_lock = threading.Lock()


def send(conn, obj):
    try:
        conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        return True
    except OSError:
        return False


def handle(conn, addr):
    room = None
    player = None
    buf = b""
    try:
        while True:
            data = conn.recv(4096)
            if not data:
                break
            buf += data
            if len(buf) > MAX_LINE:
                break
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if not isinstance(msg, dict):
                    continue

                if msg.get("type") == "hello" and player is None:
                    room = str(msg.get("room") or "ROOM1")[:32]
                    with rooms_lock:
                        members = rooms.setdefault(room, {})
                        if len(members) >= 2:
                            send(conn, {"type": "error", "message": "room full"})
                            return
                        player = 1 if 1 not in members else 2
                        members[player] = conn
                        both = len(members) == 2
                        conns = dict(members)
                    print(f"[server] {addr} joined room={room} as P{player}", flush=True)
                    send(conn, {"type": "welcome", "player": player, "room": room})
                    if both:
                        for no, c in conns.items():
                            send(c, {"type": "start", "player": no, "room": room})
                    continue

                if player is None:
                    send(conn, {"type": "error", "message": "send hello first"})
                    continue
                if msg.get("type") == "ping":
                    send(conn, {"type": "pong", "t": msg.get("t")})
                    continue

                # Relay everything else (input/state/chat...) to the opponent.
                msg["from"] = player
                with rooms_lock:
                    opponent = rooms.get(room, {}).get(3 - player)
                if opponent is not None:
                    send(opponent, msg)
    except OSError:
        pass
    finally:
        if room is not None and player is not None:
            with rooms_lock:
                members = rooms.get(room, {})
                members.pop(player, None)
                opponent = members.get(3 - player)
                if not members:
                    rooms.pop(room, None)
            print(f"[server] P{player} left room={room}", flush=True)
            if opponent is not None:
                send(opponent, {"type": "opponent_left", "from": player})
        try:
            conn.close()
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((args.host, args.port))
    srv.listen(16)
    print(f"[server] listening on {args.host}:{args.port} (Ctrl+C to stop)", flush=True)
    try:
        while True:
            conn, addr = srv.accept()
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("[server] stopped")
    finally:
        srv.close()


if __name__ == "__main__":
    main()

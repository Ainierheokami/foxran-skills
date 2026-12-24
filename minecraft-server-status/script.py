"""查 Minecraft 服务器的在线人数，直接问服务器，只用标准库。

用法: python script.py [--java | --bedrock] 地址[:端口] [更多地址 ...]
"""
import argparse
import json
import re
import secrets
import socket
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor

JAVA_PORT, BEDROCK_PORT = 25565, 19132
TIMEOUT = 5.0
MAX_REPLY = 4 * 1024 * 1024
RAKNET_MAGIC = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
PLAYER_NAME = re.compile(r"[^\s§:|]{1,32}")


class QueryError(Exception):
    pass


def varint(value):
    value &= 0xFFFFFFFF
    out = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def read_exact(sock, size, deadline):
    data = bytearray()
    while len(data) < size:
        left = deadline - time.monotonic()
        if left <= 0:
            raise socket.timeout()
        sock.settimeout(left)
        chunk = sock.recv(min(65536, size - len(data)))
        if not chunk:
            raise QueryError("服务器中途断开了连接")
        data += chunk
    return bytes(data)


def read_varint(read):
    value = 0
    for shift in range(0, 35, 7):
        byte = read(1)[0]
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value
    raise QueryError("回的不是 Minecraft 的数据")


def plain(text):
    """MOTD 和版本名可能是带格式的 JSON，取出纯文字。"""
    if isinstance(text, list):
        return "".join(plain(part) for part in text)
    if isinstance(text, dict):
        return plain(text.get("text", text.get("translate", ""))) + plain(text.get("extra", []))
    return "" if text is None else re.sub("§.", "", str(text))


def one_line(text):
    return " ".join(plain(text).split())[:120]


def query_java(host, port, shown_host):
    name = shown_host.encode("idna") if not shown_host.isascii() else shown_host.encode()
    handshake = b"\x00" + varint(-1) + varint(len(name)) + name + struct.pack(">H", port) + b"\x01"
    deadline = time.monotonic() + TIMEOUT
    with socket.create_connection((host, port), timeout=TIMEOUT) as sock:
        sock.sendall(varint(len(handshake)) + handshake + b"\x01\x00")
        size = read_varint(lambda count: read_exact(sock, count, deadline))
        if not 0 < size <= MAX_REPLY:
            raise QueryError("回的不是 Minecraft 的数据")
        packet = read_exact(sock, size, deadline)
    position = 0

    def take(count):
        nonlocal position
        position += count
        if position > len(packet):
            raise QueryError("回的数据不完整")
        return packet[position - count:position]

    if read_varint(take) != 0:
        raise QueryError("回的不是服务器状态")
    status = json.loads(take(read_varint(take)))
    players = status.get("players") or {}
    # 有的服务器拿名单位置写广告，带空格、颜色码的不是玩家名
    names = [str(item.get("name", "")) for item in players.get("sample") or [] if isinstance(item, dict)]
    return {
        "edition": "Java 版",
        "online": players.get("online"),
        "max": players.get("max"),
        "names": [item for item in names if PLAYER_NAME.fullmatch(item)],
        "version": one_line((status.get("version") or {}).get("name", "")),
        "motd": one_line(status.get("description", "")),
    }


def query_bedrock(host, port, _shown_host):
    ping = b"\x01" + struct.pack(">Q", int(time.time() * 1000)) + RAKNET_MAGIC + secrets.token_bytes(8)
    family, kind, proto, _, address = socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)[0]
    with socket.socket(family, kind, proto) as sock:
        sock.connect(address)
        sock.settimeout(TIMEOUT / 2)
        for attempt in range(2):  # UDP 会丢包，再问一次
            sock.send(ping)
            try:
                reply = sock.recv(4096)
                break
            except socket.timeout:
                if attempt:
                    raise
    if reply[:1] != b"\x1c" or len(reply) < 35:
        raise QueryError("回的不是 Minecraft 的数据")
    fields = reply[35:].decode("utf-8", "replace").split(";")
    if len(fields) < 6:
        raise QueryError("回的数据不完整")
    return {
        "edition": "基岩版", "online": fields[4], "max": fields[5], "names": [],
        "version": one_line(fields[3]), "motd": one_line(" ".join([fields[1], *fields[7:8]])),
    }


def skip_name(data, position):
    while True:
        length = data[position]
        if length >= 0xC0:
            return position + 2
        position += 1
        if not length:
            return position
        position += length


def read_name(data, position):
    labels = []
    for _ in range(64):
        length = data[position]
        if length >= 0xC0:
            position = (length & 0x3F) << 8 | data[position + 1]
            continue
        if not length:
            break
        labels.append(data[position + 1:position + 1 + length].decode("ascii", "replace"))
        position += 1 + length
    return ".".join(labels)


def lookup_srv(host):
    """很多服务器不写端口，靠 _minecraft._tcp 的 SRV 记录指到真正的地址；没有就返回 None。"""
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as file:
            servers = re.findall(r"^\s*nameserver\s+(\S+)", file.read(), re.M)
        query_id = secrets.token_bytes(2)
        labels = f"_minecraft._tcp.{host.encode('idna').decode()}".strip(".").split(".")
        question = b"".join(bytes([len(label)]) + label.encode() for label in labels) + b"\x00\x00\x21\x00\x01"
        request = query_id + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + question
    except (OSError, UnicodeError):
        return None
    for server in servers[:2]:
        try:
            family = socket.AF_INET6 if ":" in server else socket.AF_INET
            with socket.socket(family, socket.SOCK_DGRAM) as sock:
                sock.settimeout(2)
                sock.connect((server, 53))
                sock.send(request)
                data = sock.recv(4096)
            if data[:2] != query_id:
                continue
            position = 12 + len(question)
            records = []
            for _ in range(struct.unpack(">H", data[6:8])[0]):
                position = skip_name(data, position)
                kind, _, _, length = struct.unpack(">HHIH", data[position:position + 10])
                position += 10
                if kind == 33:
                    priority, weight, port = struct.unpack(">HHH", data[position:position + 6])
                    records.append((priority, -weight, read_name(data, position + 6), port))
                position += length
            if records:
                _, _, target, port = min(records)
                return (target, port) if target else None
            return None
        except (OSError, IndexError, struct.error):
            continue
    return None


def split_address(text):
    text = re.sub(r"^\w+://", "", text.strip()).rstrip("/")
    match = re.fullmatch(r"\[([^\]]+)\](?::(\d+))?", text) or re.fullmatch(r"([^:\s]+)(?::(\d+))?", text)
    if match:
        host, port = match.group(1), match.group(2)
    elif is_ip(text):
        host, port = text, None  # 没加方括号的 IPv6
    else:
        raise QueryError("地址写得不对，应该是 域名、域名:端口 或 IP:端口")
    if port is not None and not 0 < int(port) < 65536:
        raise QueryError("端口不对")
    return host, int(port) if port else None


def is_ip(host):
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(family, host)
            return True
        except OSError:
            pass
    return False


def this_machine():
    """在容器里 localhost 是容器自己，换成宿主机的地址。"""
    try:
        return socket.gethostbyname("host.docker.internal")
    except OSError:
        pass
    try:
        with open("/proc/net/route", encoding="ascii") as file:
            for line in file.readlines()[1:]:
                fields = line.split()
                if fields[1] == "00000000":
                    return socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
    except (OSError, IndexError, ValueError):
        pass
    return "127.0.0.1"


def reason(error):
    if isinstance(error, socket.gaierror):
        return "域名解析不到，地址可能写错了（也可能是沙盒没有网络）"
    if isinstance(error, (socket.timeout, TimeoutError)):
        return "没有回应：服务器没开、端口不对，或被防火墙挡了"
    if isinstance(error, ConnectionRefusedError):
        return "连接被拒绝：服务器没开，或端口不对"
    if isinstance(error, QueryError):
        return str(error)
    if isinstance(error, ValueError):
        return "回的数据看不懂，可能不是 Minecraft 服务器"
    return f"连不上（{error}）"


def check(address, edition):
    try:
        host, port = split_address(address)
    except QueryError as error:
        return f"{address}：{error}"
    target = this_machine() if host in ("localhost", "127.0.0.1", "::1") else host
    errors = []
    if edition != "bedrock":
        srv = None if port or is_ip(target) else lookup_srv(target)
        java_host, java_port = srv or (target, port or JAVA_PORT)
        started = time.monotonic()
        try:
            return describe(address, query_java(java_host, java_port, host), started)
        except (OSError, ValueError, QueryError) as error:
            errors.append(("Java 版", java_port, reason(error)))
    if edition != "java":
        started = time.monotonic()
        try:
            return describe(address, query_bedrock(target, port or BEDROCK_PORT, host), started)
        except (OSError, ValueError, QueryError) as error:
            errors.append(("基岩版", port or BEDROCK_PORT, reason(error)))
    return f"{address}：没查到\n" + "\n".join(f"  {name}（端口 {number}）：{why}" for name, number, why in errors)


def describe(address, found, started):
    online = found["online"]
    lines = [f"{address}：在线（{found['edition']}，{(time.monotonic() - started) * 1000:.0f} ms）"]
    lines.append("  人数：服务器没公开" if online is None else f"  人数：{online} / {found['max']}")
    if found["names"]:
        whole = str(online) == str(len(found["names"]))
        lines.append(f"  {'在线玩家' if whole else '部分在线玩家'}：{'、'.join(found['names'])}")
    if found["version"]:
        lines.append(f"  版本：{found['version']}")
    if found["motd"]:
        lines.append(f"  简介：{found['motd']}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="查 Minecraft 服务器在线人数")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--java", dest="edition", action="store_const", const="java", help="只查 Java 版")
    group.add_argument("--bedrock", dest="edition", action="store_const", const="bedrock", help="只查基岩版")
    parser.add_argument("addresses", nargs="+", metavar="地址[:端口]")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with ThreadPoolExecutor(max_workers=8) as pool:
        print("\n\n".join(pool.map(lambda item: check(item, args.edition), args.addresses[:20])))


if __name__ == "__main__":
    main()

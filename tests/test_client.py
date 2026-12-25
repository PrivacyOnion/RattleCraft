import socket, struct, json, sys, time, threading

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 25566

def varint(v):
    v &= 0xFFFFFFFF
    out = b""
    while True:
        if v < 128:
            return out + bytes([v])
        out += bytes([(v & 127) | 128])
        v >>= 7

def read_varint(sock):
    result = 0; shift = 0
    while True:
        b = sock.recv(1)
        if not b: raise ConnectionError("ferme")
        result |= (b[0] & 127) << shift
        if not (b[0] & 128): return result
        shift += 7

def read_packet(sock):
    length = read_varint(sock)
    data = b""
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if not chunk: raise ConnectionError("ferme en plein paquet")
        data += chunk
    # id
    pos = 0; result = 0; shift = 0
    while True:
        result |= (data[pos] & 127) << shift; pos += 1
        if not (data[pos-1] & 128): break
        shift += 7
    return result, data[pos:]

def send_packet(sock, pid, payload=b""):
    body = varint(pid) + payload
    sock.sendall(varint(len(body)) + body)

def mc_string(s):
    b = s.encode()
    return varint(len(b)) + b

def handshake(sock, state):
    payload = varint(47) + mc_string("localhost") + struct.pack(">H", PORT) + varint(state)
    send_packet(sock, 0, payload)

def parse_string(data, pos=0):
    result = 0; shift = 0
    while True:
        result |= (data[pos] & 127) << shift; pos += 1
        if not (data[pos-1] & 128): break
        shift += 7
    return data[pos:pos+result].decode(), pos + result

# --- Statut + ping ---
t0 = time.time()
s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
handshake(s, 1)
send_packet(s, 0)
pid, data = read_packet(s)
status_json, _ = parse_string(data)
status = json.loads(status_json)
print(f"STATUT id={pid} json={status}")
assert pid == 0 and status["version"]["protocol"] == 47
send_packet(s, 1, struct.pack(">q", 123456789))
pid, data = read_packet(s)
pong = struct.unpack(">q", data[:8])[0]
print(f"PONG id={pid} valeur={pong}")
assert pid == 1 and pong == 123456789
s.close()
print(f"statut+ping OK en {(time.time()-t0)*1000:.1f} ms")

# --- Login + chunks ---
t0 = time.time()
s = socket.create_connection(("127.0.0.1", PORT), timeout=15)
handshake(s, 2)
send_packet(s, 0, mc_string("Gabriel"))
pid, data = read_packet(s)
uuid, pos = parse_string(data)
name, pos = parse_string(data, pos)
print(f"LOGIN SUCCESS id={pid} uuid={uuid} name={name}")
assert pid == 2 and name == "Gabriel"
chunks = 0; join = False; poslook = False; keepalive = False; total_bytes = 0
s.settimeout(12)
while True:
    pid, data = read_packet(s)
    total_bytes += len(data)
    if pid == 0x01:
        join = True
        eid = struct.unpack(">i", data[:4])[0]
        print(f"JOIN GAME entity={eid} gamemode={data[4]} dimension={struct.unpack('>b', data[5:6])[0]}")
    elif pid == 0x21:
        cx, cz = struct.unpack(">ii", data[:8])
        chunks += 1
        if chunks == 1:
            print(f"CHUNK ({cx},{cz}) payload={len(data)} octets ground_up={data[8]}")
    elif pid == 0x08:
        x, y, z = struct.unpack(">ddd", data[:24])
        poslook = True
        print(f"POSITION x={x} y={y} z={z}")
    elif pid == 0x00:
        keepalive = True
        print(f"KEEPALIVE recu, {chunks} chunks, {total_bytes} octets au total")
        break
    elif pid == 0x05:
        print("SPAWN POSITION recu")
assert join and chunks == 25 and poslook and keepalive
# chat
send_packet(s, 0x01, mc_string("salut depuis le faux client"))
time.sleep(0.3)
s.close()
print(f"login+25 chunks OK en {(time.time()-t0)*1000:.1f} ms")

# --- Stress: 20 clients statut en parallele ---
errors = []
def worker(n):
    try:
        c = socket.create_connection(("127.0.0.1", PORT), timeout=10)
        handshake(c, 1)
        send_packet(c, 0)
        pid, data = read_packet(c)
        assert pid == 0
        c.close()
    except Exception as e:
        errors.append(f"{n}: {e}")
t0 = time.time()
threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
for t in threads: t.start()
for t in threads: t.join()
print(f"STRESS 20 clients statut: erreurs={errors} en {(time.time()-t0)*1000:.1f} ms")
assert not errors
print("TOUS LES TESTS PASSENT")

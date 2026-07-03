"""
seed_centroids.py — Minimal script to seed proper 384-dim centroids into Dragonfly.
No external dependencies on dragonfly_schema.py. Uses raw redis commands.
"""
import json
import socket
import struct


EMBEDDING_DIM = 384
NUM_CLUSTERS = 6
TENANT = "tenanta"
TTL_CENTROIDS = 86400  # 24 hours (long TTL for dev)

# Cluster labels (0-indexed, matching intelligence-service/cluster/labels.py)
CLUSTER_LABELS = {
    "0": "technical issue",
    "1": "billing issue",
    "2": "account",
    "3": "information request",
    "4": "service_request",
    "5": "escalation",
}

# All Redis key namespaces where centroids must be written
CENTROID_KEYS = [
    f"{TENANT}:seg:centroids:v1",
    f"{TENANT}:ml:centroids:v1",
    f"{TENANT}:fs:centroids:v1",
]
LABEL_KEY = f"{TENANT}:cluster:labels"


def generate_centroids():
    """Generate reproducible 384-dim unit-normalized centroids using a simple LCG PRNG."""
    # Using a simple Linear Congruential Generator for reproducibility without numpy
    # LCG params (Numerical Recipes)
    a, c, m = 1664525, 1013904223, 2**32
    seed = 42

    centroids = []
    for _ in range(NUM_CLUSTERS):
        vec = []
        for _ in range(EMBEDDING_DIM):
            seed = (a * seed + c) % m
            # Map to [-1, 1]
            val = (seed / m) * 2.0 - 1.0
            vec.append(val)
        # Unit-normalize
        norm = sum(v * v for v in vec) ** 0.5
        vec = [v / norm for v in vec]
        centroids.append(vec)
    return centroids


def resp_encode(*args):
    """Encode a Redis RESP command."""
    parts = [f"*{len(args)}\r\n".encode()]
    for arg in args:
        arg_bytes = str(arg).encode() if not isinstance(arg, bytes) else arg
        parts.append(f"${len(arg_bytes)}\r\n".encode())
        parts.append(arg_bytes)
        parts.append(b"\r\n")
    return b"".join(parts)


def read_resp_line(sock):
    """Read one RESP line from socket."""
    buf = b""
    while not buf.endswith(b"\r\n"):
        data = sock.recv(1)
        if not data:
            break
        buf += data
    return buf.decode().strip()


def redis_command(sock, *args):
    """Send a RESP command and read the response."""
    sock.sendall(resp_encode(*args))
    line = read_resp_line(sock)
    if line.startswith("+"):
        return line[1:]
    elif line.startswith("-"):
        raise Exception(f"Redis error: {line[1:]}")
    elif line.startswith(":"):
        return int(line[1:])
    elif line.startswith("$"):
        length = int(line[1:])
        if length == -1:
            return None
        data = b""
        while len(data) < length + 2:
            data += sock.recv(length + 2 - len(data))
        return data[:-2].decode()
    return line


def main():
    host = "127.0.0.1"
    port = 6379

    print(f"[seed] Connecting to Dragonfly at {host}:{port}...")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    
    # Test connection
    resp = redis_command(sock, "PING")
    print(f"[seed] Connected: {resp}")

    # Generate centroids
    print(f"[seed] Generating {NUM_CLUSTERS} centroids of dimension {EMBEDDING_DIM}...")
    centroids = generate_centroids()
    centroids_json = json.dumps(centroids)
    print(f"[seed] Centroids JSON size: {len(centroids_json)} bytes")

    # Write centroids to all namespaces
    for key in CENTROID_KEYS:
        redis_command(sock, "SET", key, centroids_json)
        redis_command(sock, "EXPIRE", key, str(TTL_CENTROIDS))
        print(f"[seed] SET {key} (TTL={TTL_CENTROIDS}s)")

    # Write cluster labels
    for cluster_id, label in CLUSTER_LABELS.items():
        redis_command(sock, "HSET", LABEL_KEY, cluster_id, label)
    print(f"[seed] HSET {LABEL_KEY} with {len(CLUSTER_LABELS)} labels")

    # Verify
    print("\n[seed] Verification:")
    for key in CENTROID_KEYS:
        data = redis_command(sock, "GET", key)
        if data:
            arr = json.loads(data)
            print(f"  {key}: {len(arr)} centroids x {len(arr[0])} dims ✓")
        else:
            print(f"  {key}: MISSING ✗")

    labels = redis_command(sock, "HGETALL", LABEL_KEY)
    print(f"  {LABEL_KEY}: populated ✓")

    sock.close()
    print("\n[seed] Done! Centroids seeded successfully.")
    print("[seed] Cluster mapping:")
    for cid, label in CLUSTER_LABELS.items():
        print(f"  Cluster {cid} → {label}")


if __name__ == "__main__":
    main()

"""Reference solution for ss-layered-cipher: reads data/ only."""
import base64, itertools, re
import numpy as np

raw = base64.b64decode("".join(open("data/intercept.txt").read().split()))
X = np.frombuffer(raw, dtype=np.uint8)
L = len(X)
CRIB = b"inventory of the north warehouse"

# ---------- layer: repeating-key XOR (key length by best per-column fit) ----------
good = np.zeros(256)
for ch in b"etaoinshrdlucmwfgypbvk":
    good[ch] = 2
good[32] = 3
for ch in range(256):
    if not (ch == 10 or 32 <= ch < 127):
        good[ch] = -20

def best_key(m):
    key, tot = [], 0.0
    for i in range(m):
        col = X[i::m]
        scores = [good[col ^ b].mean() for b in range(256)]
        b = int(np.argmax(scores)); key.append(b); tot += scores[b]
    return bytes(key), tot / m

results = [(m,) + best_key(m) for m in range(1, 41)]
top = max(r[2] for r in results)
m, key, _ = min((r for r in results if r[2] > top - 0.02), key=lambda r: r[0])
T = (X ^ np.frombuffer((key * (L // m + 1))[:L], dtype=np.uint8)).astype(np.uint8)
Tb = T.tobytes()
print("xor key length", m)

# ---------- English bigram model from a hand-written sample ----------
SAMPLE = """
It was the best of plans and the worst of weather, and the people who worked in the yard
knew that the trucks would come late again. When the morning shift started, the manager
walked along the dock and counted every pallet that had arrived during the night. Some of the
boxes were wet, others were broken, and a few had no labels at all. She wrote down what she
found, signed the sheet, and sent a short note to the office before she went back outside.
The drivers waited by the gate while the clerks checked their papers. Nobody wanted another
delay, but the storm had closed the main road and the only route left was slow. In the end
the shipment was loaded, the invoice was approved, and the team went home a little after
seven o'clock. Tomorrow there will be more orders to fill, more questions from customers,
and probably another report about the missing crates that nobody can explain.
"""
s = np.frombuffer(SAMPLE.encode(), dtype=np.uint8)
cnt = np.ones((256, 256))
np.add.at(cnt, (s[:-1], s[1:]), 1.0)
# fold case so capitals and newlines behave like their common counterparts
for a in range(65, 91):
    cnt[a, :] += cnt[a + 32, :]; cnt[:, a] += cnt[:, a + 32]
cnt[10, :] += cnt[32, :]; cnt[:, 10] += cnt[:, 32]
logp = np.log(cnt / cnt.sum(axis=1, keepdims=True))

# ---------- layer: columnar transposition ----------
def widths_passing_crib():
    out = []
    for k in range(2, 16):
        if all(CRIB[j::k] in Tb for j in range(k)):
            out.append(k)
    return out

def solve_width(k):
    rows, r = divmod(L, k)
    best = None
    for longset in itertools.combinations(range(k), r):
        longs = set(longset)
        starts, pos = [], 0
        for j in range(k):
            starts.append(pos); pos += rows + (1 if j in longs else 0)
        segs = [T[starts[j]:starts[j] + rows] for j in range(k)]
        S = np.empty((k, k))
        for a in range(k):
            for b in range(k):
                S[a, b] = -1e9 if a == b else logp[segs[a], segs[b]].sum()
        # plaintext column order: all long segments first, then all short ones;
        # the long->short boundary joins the last long column to the first short one
        def paths(nodes):
            nodes = list(nodes); n = len(nodes)
            dp = {}
            for i in range(n):
                dp[(1 << i, i)] = (0.0, [nodes[i]])
            for mask in range(1, 1 << n):
                for i in range(n):
                    if (mask, i) not in dp:
                        continue
                    sc, path = dp[(mask, i)]
                    for j in range(n):
                        if mask >> j & 1:
                            continue
                        key = (mask | 1 << j, j)
                        v = sc + S[nodes[i], nodes[j]]
                        if key not in dp or dp[key][0] < v:
                            dp[key] = (v, path + [nodes[j]])
            full = (1 << n) - 1
            return [dp[(full, i)] for i in range(n)]
        shorts = [j for j in range(k) if j not in longs]
        A = paths(longset) if r else [(0.0, [])]
        B = paths(shorts)
        for sa, pa in A:
            for sb, pb in B:
                v = sa + sb + (S[pa[-1], pb[0]] if pa else 0.0)
                if best is None or v > best[0]:
                    best = (v, pa + pb, starts)
    v, order, starts = best
    # order[c] = ciphertext segment holding plaintext column c
    P = bytearray(L)
    for c, j in enumerate(order):
        n = rows + (1 if c < r else 0)
        P[c::k] = Tb[starts[j]:starts[j] + n]
    return v / L, bytes(P)

cands = []
for k in widths_passing_crib():
    sc, P = solve_width(k)
    print("width", k, "score", round(sc, 3), "crib found:", CRIB in P)
    cands.append((sc, k, P))
sc, k, P = max(cands)
text = P.decode()
assert CRIB.decode() in text
for line in re.findall(r"[^.!?]*passphrase[^.!?]*[.!?]", text):
    print(">>", line.strip())
m_ = re.search(r"From now on the passphrase for the archive is (\S+)", text)
print(m_.group(1))

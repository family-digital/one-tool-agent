"""Reference solution: adapter trimming, k-mer counting on both strands, de Bruijn
graph of solid k-mers, unitig compaction, copy number from coverage, Eulerian
circuit of the unitig multigraph (unique for a circle with a twice-repeated
segment), then the EcoRI (G^AATTC) digest of the circle."""
import gzip
import sys
from collections import Counter, defaultdict

K = 41
SOLID = 5
ADAPTER_HEAD = "AGATCGGAAGAGC"
COMP = str.maketrans("ACGTN", "TGCAN")
rc = lambda s: s.translate(COMP)[::-1]

reads = []
with gzip.open("data/reads.fastq.gz", "rt") as f:
    while True:
        h = f.readline()
        if not h:
            break
        s = f.readline().strip(); f.readline(); q = f.readline().strip()
        i = s.find(ADAPTER_HEAD)
        if i >= 0:
            s = s[:i]
        reads.append(s)
counts = Counter()
for s in reads:
    for t in (s, rc(s)):
        for i in range(len(t) - K + 1):
            km = t[i:i + K]
            if "N" not in km:
                counts[km] += 1
solid = {k: c for k, c in counts.items() if c >= SOLID}
print(f"# reads {len(reads)}, distinct k-mers {len(counts)}, solid {len(solid)}", file=sys.stderr)

def succ(k):
    return [k[1:] + b for b in "ACGT" if k[1:] + b in solid]
def pred(k):
    return [b + k[:-1] for b in "ACGT" if b + k[:-1] in solid]

# unitigs: maximal non-branching paths
def is_start(k):
    p = pred(k)
    return len(p) != 1 or len(succ(p[0])) != 1
unitigs, used = [], set()
for k in solid:
    if k in used or not is_start(k):
        continue
    path = [k]; used.add(k)
    while True:
        s = succ(path[-1])
        if len(s) != 1 or len(pred(s[0])) != 1 or s[0] in used:
            break
        path.append(s[0]); used.add(s[0])
    unitigs.append(path)
for k in solid:                                   # isolated cycles (no branch at all)
    if k not in used:
        path = [k]; used.add(k)
        while True:
            s = succ(path[-1])
            if s[0] in used:
                break
            path.append(s[0]); used.add(s[0])
        unitigs.append(path)
info = []
for p in unitigs:
    seq = p[0] + "".join(x[-1] for x in p[1:])
    cov = sum(solid[x] for x in p) / len(p)
    info.append(dict(seq=seq, first=p[0], last=p[-1], cov=cov, n=len(p)))
base = sorted(info, key=lambda d: -d["n"])[0]["cov"]
for d in info:
    d["copies"] = max(0, round(d["cov"] / base))
big = [d for d in info if d["copies"] > 0]
print("# unitigs (length, mean k-mer coverage, copies):",
      sorted(((len(d["seq"]), round(d["cov"], 1), d["copies"]) for d in big), reverse=True)[:12], file=sys.stderr)

# unitig multigraph; one strand's component; Eulerian circuit (Hierholzer)
idx_first = {d["first"]: i for i, d in enumerate(big)}
nexts = {i: [idx_first[s] for s in succ(d["last"]) if s in idx_first] for i, d in enumerate(big)}
start = max(range(len(big)), key=lambda i: big[i]["n"])
comp, stack = set(), [start]
while stack:
    u = stack.pop()
    if u in comp:
        continue
    comp.add(u); stack += nexts[u]
# edges of the multigraph: each traversal of a unitig ends at a junction;
# remaining uses of each unitig
left = {i: big[i]["copies"] for i in comp}
circuit, stack = [], [start]
left[start] -= 1
while stack:
    u = stack[-1]
    nx = [v for v in nexts[u] if left[v] > 0]
    if nx:
        left[nx[0]] -= 1
        stack.append(nx[0])
    else:
        circuit.append(stack.pop())
circuit = circuit[::-1][:-1] if circuit[0] == circuit[-1] and len(circuit) > 1 else circuit[::-1]
assert all(v == 0 for v in left.values()), "unitig copies not all used"
# spell the circle: consecutive unitigs overlap by K-1
genome = "".join(big[i]["seq"][K - 1:] for i in circuit)
L = len(genome)
print(f"# circle from {len(circuit)} unitig traversals, length {L}", file=sys.stderr)
circ = genome + genome[:5]
cuts = sorted({(i + 1) % L for i in range(L) if circ[i:i + 6] == "GAATTC"})
frags = sorted((cuts[(j + 1) % len(cuts)] - cuts[j]) % L or L for j in range(len(cuts)))
assert sum(frags) == L
print(",".join(map(str, frags)))

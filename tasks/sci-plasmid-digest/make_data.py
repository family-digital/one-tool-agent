"""Generate data/ for sci-plasmid-digest and print the ground truth: EcoRI
fragment sizes of the circular plasmid, ascending."""
import os
import gzip
import numpy as np

rng = np.random.default_rng(55120)
os.makedirs("data", exist_ok=True)
BASES = np.array(list("ACGT"))
COMP = str.maketrans("ACGTN", "TGCAN")

def rand_seq(n, gc=0.52):
    p = [(1 - gc) / 2, gc / 2, gc / 2, (1 - gc) / 2]
    return "".join(rng.choice(BASES, n, p=p))

def scrub(s, site="GAATTC"):
    # remove accidental sites so the planted ones are the only ones
    while site in s:
        i = s.index(site)
        s = s[:i + 2] + ("C" if s[i + 2] != "C" else "G") + s[i + 3:]
    return s

def plant(s, pos, site="GAATTC"):
    return s[:pos] + site + s[pos + len(site):]

R = scrub(rand_seq(470))
R = plant(R, 212)
X = scrub(rand_seq(2860))
for p in (640, 1931):
    X = plant(X, p)
Y = scrub(rand_seq(3105))
Y = plant(Y, 2418)
genome = X + R + Y + R            # circular: ...X R Y R X...
L = len(genome)
circ = genome + genome
assert circ.count("GAATTC") - genome[-5:].__add__(genome[:5]).count("GAATTC") >= 0
# cut positions (G^AATTC) on the circle
cuts = sorted({(i + 1) % L for i in range(L) if circ[i:i + 6] == "GAATTC"})
frags = sorted(((cuts[(k + 1) % len(cuts)] - cuts[k]) % L) or L for k in range(len(cuts)))
assert sum(frags) == L

# rotate the circle to an arbitrary origin, reads are drawn from it
origin = int(rng.integers(L))
g = genome[origin:] + genome[:origin]
g2 = g + g[:400]

# Illumina's TruSeq adapter, the one real sequencing libraries carry. Oligonucleotide sequences (c) Illumina, Inc.
ADAPTER = "AGATCGGAAGAGCACACGTCTGAACTCCAGTCACATCACGATCTCGTATGCCGTCTTCTGCTTG"
RL = 150
host = rand_seq(400000, gc=0.505)

def qual_profile(n):
    pos = np.arange(n)
    mean_q = 37 - 21 * (pos / n) ** 2
    return np.clip(np.round(mean_q + rng.normal(0, 3, n)), 2, 41).astype(int)

def sequence_read(frag):
    q = qual_profile(len(frag))
    perr = 10 ** (-q / 10)
    s = list(frag)
    for i in range(len(s)):
        if rng.uniform() < perr[i]:
            s[i] = rng.choice([b for b in "ACGT" if b != s[i]])
        if q[i] <= 3:
            s[i] = "N"; q[i] = 2
    out = "".join(s)
    # rare single-base indels
    if rng.uniform() < 0.02:
        j = int(rng.integers(10, len(out) - 10))
        out = out[:j] + out[j + 1:] + rng.choice(BASES) if rng.uniform() < 0.5 else out[:j] + rng.choice(BASES) + out[j:-1]
    return out, "".join(chr(33 + int(x)) for x in q)

records = []
n_reads = int(L * 34 / RL)
for i in range(n_reads):
    st = int(rng.integers(L))
    frag = g2[st:st + RL]
    if rng.uniform() < 0.025:                     # short insert: read runs into the adapter
        ins = int(rng.integers(60, 140))
        frag = (g2[st:st + ins] + ADAPTER + "A" * RL)[:RL]
        if rng.uniform() < 0.5:
            frag = (g2[st:st + ins].translate(COMP)[::-1] + ADAPTER + "A" * RL)[:RL]
    elif rng.uniform() < 0.5:
        frag = frag.translate(COMP)[::-1]
    records.append(sequence_read(frag))
for i in range(int(n_reads * 0.04)):              # host-genome contamination
    st = int(rng.integers(len(host) - RL))
    frag = host[st:st + RL]
    if rng.uniform() < 0.5:
        frag = frag.translate(COMP)[::-1]
    records.append(sequence_read(frag))
order = rng.permutation(len(records))
with gzip.open("data/reads.fastq.gz", "wt", compresslevel=9) as f:
    for k, i in enumerate(order):
        s, q = records[i]
        f.write(f"@read{k + 1:05d}\n{s}\n+\n{q}\n")
print(f"# genome length {L}, cuts {len(cuts)}, reads {len(records)}")
print(",".join(map(str, frags)))

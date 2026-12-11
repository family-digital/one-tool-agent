"""Generator for ss-layered-cipher. Writes data/ and prints the ground truth."""
import base64, os, random, textwrap

rng = random.Random(77031)

DET = ["the", "the", "the", "a", "every", "each", "our", "this", "that", "no"]
ADJ = ["late", "heavy", "small", "damaged", "sealed", "cold", "old", "new", "urgent", "empty",
       "careful", "weekly", "regional", "missing", "spare", "second", "final", "early", "quiet", "large"]
NOUN = ["shipment", "pallet", "driver", "manager", "report", "truck", "order", "invoice", "crate",
        "supplier", "clerk", "forklift", "shelf", "count", "audit", "door", "schedule", "customer",
        "carrier", "label", "record", "team", "office", "budget", "plan", "route", "dock", "ledger",
        "freezer", "inspector", "contract", "delivery", "warehouse", "container", "estimate"]
VERB_T = ["checked", "moved", "delayed", "approved", "lost", "found", "signed", "counted", "opened",
          "loaded", "returned", "reviewed", "repaired", "ordered", "cancelled", "replaced", "marked",
          "inspected", "recorded", "sent", "received", "weighed", "stored", "cleared"]
VERB_I = ["arrived", "waited", "failed", "stopped", "started", "left", "returned", "complained",
          "agreed", "improved", "closed", "worked late", "came back", "slowed down"]
ADV = ["again", "yesterday", "today", "quickly", "slowly", "twice", "on time", "without notice",
       "before noon", "after the storm", "last week", "this morning", "at night", "as expected"]
PREP = ["in", "on", "near", "behind", "under", "for", "with", "from", "beside", "at"]
SUB = ["because", "although", "when", "while", "after", "before", "since", "unless"]
OPEN = ["As far as we can tell,", "In short,", "For the record,", "Meanwhile,", "However,",
        "On the other hand,", "To be clear,", "In any case,", "Once again,", "Frankly,"]

def np_(depth=0):
    s = rng.choice(DET)
    if rng.random() < 0.5:
        s += " " + rng.choice(ADJ)
    s += " " + rng.choice(NOUN)
    if depth == 0 and rng.random() < 0.3:
        s += " " + rng.choice(PREP) + " " + np_(1)
    return s

def clause():
    if rng.random() < 0.6:
        c = np_() + " " + rng.choice(["was", "has been", "will be", "is"]) + " " + rng.choice(VERB_T)
    elif rng.random() < 0.5:
        c = np_() + " " + rng.choice(VERB_T) + " " + np_()
    else:
        c = np_() + " " + rng.choice(VERB_I)
    if rng.random() < 0.5:
        c += " " + rng.choice(ADV)
    return c

def sentence():
    s = clause()
    r = rng.random()
    if r < 0.25:
        s += " " + rng.choice(SUB) + " " + clause()
    elif r < 0.4:
        s += ", and " + clause()
    elif r < 0.5:
        s += ", but " + clause()
    if rng.random() < 0.15:
        s = rng.choice(OPEN) + " " + s
    s = s[0].upper() + s[1:]
    return s + rng.choice([".", ".", ".", ".", "!", "?"]) if r < 0.97 else s + "."

WORDS = ["amber", "basalt", "cobalt", "dune", "ember", "fjord", "garnet", "hollow", "iris", "juniper",
         "kestrel", "lichen", "marrow", "nectar", "obsidian", "pewter", "quill", "russet", "sorrel",
         "tundra", "umber", "vellum", "willow", "yarrow", "zephyr", "thistle", "cinder", "plume"]
pw_new = "-".join(rng.sample(WORDS, 4))
pw_old = "-".join(rng.sample([w for w in WORDS if w not in pw_new.split("-")], 4))

special = {
    9: "This memo also covers the inventory of the north warehouse, which was finished late.",
    23: f"The passphrase for the archive used to be {pw_old}, but that one was revoked on Monday.",
    31: f"From now on the passphrase for the archive is {pw_new} and nothing else.",
    40: "Anyone who still writes the revoked passphrase on a label will be asked to explain why.",
}
paras = []
k = 0
while sum(len(p) for p in paras) < 23500:
    sents = []
    for _ in range(rng.randint(3, 7)):
        sents.append(special.get(k, None) or sentence())
        k += 1
    paras.append(" ".join(sents))
text = "MEMO TO ALL SITE STAFF\n\n" + "\n\n".join(paras) + "\n\nEnd of memo.\n"
assert text.count("inventory of the north warehouse") == 1
assert all(ch == "\n" or 32 <= ord(ch) < 127 for ch in text)
P = text.encode()
L = len(P)

# layer 1: keyed columnar transposition
K = 11
assert L % K != 0
perm = list(range(K)); rng.shuffle(perm)
cols = [P[c::K] for c in range(K)]
T = b"".join(cols[c] for c in perm)
# layer 2: repeating-key XOR
xkey = bytes(rng.randrange(256) for _ in range(17))
X = bytes(b ^ xkey[i % len(xkey)] for i, b in enumerate(T))
# layer 3: base64, wrapped
B = base64.b64encode(X).decode()
import shutil; shutil.rmtree("data", ignore_errors=True)
os.makedirs("data", exist_ok=True)
with open("data/intercept.txt", "w") as f:
    f.write("\n".join(textwrap.wrap(B, 76)) + "\n")

# round-trip check
X2 = base64.b64decode("".join(open("data/intercept.txt").read().split()))
T2 = bytes(b ^ xkey[i % len(xkey)] for i, b in enumerate(X2))
lens = [len(cols[c]) for c in range(K)]
out = [None] * K; pos = 0
for c in perm:
    out[c] = T2[pos:pos + lens[c]]; pos += lens[c]
P2 = bytes(out[i % K][i // K] for i in range(L))
assert P2 == P
print("length", L, "rows", L // K, "remainder", L % K, "perm", perm, "xor-key-len", len(xkey))
print("old (revoked) passphrase:", pw_old)
print("ANSWER", pw_new)

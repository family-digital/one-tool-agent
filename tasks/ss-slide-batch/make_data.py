"""Generator for ss-slide-batch. Writes data/ and prints the ground truth.

Each solvable puzzle is the state of its connected state-space component that is farthest
from every goal state (multi-source BFS from all goal states; moves are reversible, so the
graph is undirected and that distance is the exact minimum). Unsolvable puzzles come from
components that were enumerated completely and hold no goal state.
"""
import os, random, sys
from collections import deque
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # gen_core.py, beside this file: `python -I` leaves it off the path
from gen_core import random_board, make_graph, component

CAP = 500000

def board(seed):
    rng = random.Random(seed)
    R, C = rng.choice([(6, 6), (6, 6), (6, 7), (7, 7), (7, 8), (8, 8)])
    nv = rng.randint(int(R * C / 3.6), int(R * C / 2.8))
    grid, goal = random_board(rng, R, C, rng.randint(0, 5), nv)
    return grid, goal

def trial(seed):
    grid, goal = board(seed)
    veh, start, nb = make_graph(grid)
    comp = component(start, nb, CAP)
    if comp is None:
        return (seed, "big", 0, 0, None)
    goals = [s for s in comp if s[0] + 1 == goal[1]]  # A is vehicle 0, length 2, horizontal
    if not goals:
        ar = goal[0]
        clear_row = all(grid[ar][c] != "#" for c in range(len(grid[0])))
        return (seed, "nogoal" if clear_row else "walled", len(comp), -1, min(comp))
    dist = {g: 0 for g in goals}
    dq = deque(goals)
    while dq:
        s = dq.popleft()
        for t in nb(s):
            if t not in dist:
                dist[t] = dist[s] + 1; dq.append(t)
    far = max(dist.values())
    st = min(s for s, d in dist.items() if d == far)
    return (seed, "ok", len(comp), far, st)

def render(grid, state):
    R, C = len(grid), len(grid[0])
    veh, _, _ = make_graph(grid)
    g = [["#" if grid[r][c] == "#" else "." for c in range(C)] for r in range(R)]
    for (L, h, fixed, _, ln), p in zip(veh, state):
        for i in range(ln):
            if h:
                g[fixed][p + i] = L
            else:
                g[p + i][fixed] = L
    return ["".join(row) for row in g]

if __name__ == "__main__":
    with Pool(12) as pool:
        res = pool.map(trial, range(6000), chunksize=8)
    ok = [r for r in res if r[1] == "ok" and r[2] >= 20000 and r[3] >= 10]
    ok.sort(key=lambda r: (-r[3], r[0]))
    solv = ok[:24]
    uns = [r for r in res if r[1] == "nogoal" and r[2] >= 100000]
    uns.sort(key=lambda r: (-r[2], r[0]))
    uns = uns[:4]
    chosen = solv + uns
    rng = random.Random(99)
    rng.shuffle(chosen)
    import shutil; shutil.rmtree("data", ignore_errors=True)
    os.makedirs("data", exist_ok=True)
    out = []
    answers = []
    for i, (seed, kind, size, d, st) in enumerate(chosen, 1):
        grid, goal = board(seed)
        rows = render(grid, st)
        out.append(f"puzzle {i}\nsize {len(rows)} {len(rows[0])}\ngoal A {goal[0]} {goal[1]}\n" + "\n".join(rows) + "\n")
        answers.append(d)
        print(f"puzzle {i}: seed {seed} {kind} component {size} answer {d}")
    with open("data/puzzles.txt", "w") as f:
        f.write("\n".join(out))
    print("total component states", sum(r[2] for r in chosen))
    print("ANSWER", ",".join(map(str, answers)))

"""Time a fixed piece of work, to learn how fast this machine is. Prints seconds.

It runs inside the gateway container, so it has the same processor share and Python as the documents.
It uses the standard library only: a change in the product must not change this number.
"""

import json
import math
import re
import time


def work():
    """Objects, floats, text and sorting, like a drawing package. Small, because the server needs its memory."""
    rows = []
    for index in range(10_000):
        angle = index * 0.01
        rows.append({"id": f"P-{index:06d}", "x": math.cos(angle) * index, "y": math.sin(angle) * index,
                     "tags": [index % 7, index % 11, index % 13]})
    rows.sort(key=lambda row: (row["tags"][1], row["x"]))
    area = 0.0
    for one, two in zip(rows, rows[1:]):
        area += one["x"] * two["y"] - two["x"] * one["y"]
    text = json.dumps(rows, indent=1)
    found = sum(float(value) for value in re.findall(r'"x": (-?[\d.e+-]+)', text))
    lines = "\n".join(line.strip() for line in text.splitlines())
    return len(json.loads(lines)), area, found


if __name__ == "__main__":
    work()
    start = time.perf_counter()
    for _ in range(50):
        work()
    print(f"{time.perf_counter() - start:.3f}")

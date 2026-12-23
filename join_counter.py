"""Independent Parallax sample, 23 Dec 2026. Python 3.11+, standard library only.
This checks synthetic joins. It uses no model, sponsor parser or held-out data.
"""

import sqlite3
from collections import Counter
from hashlib import sha256


def require(ok, case):
    if not ok:
        raise ValueError(case)


def number(seed, label, i):
    tag = f"Parallax:join:v1/{seed}/{label}/{i}".encode("ascii")
    return int.from_bytes(sha256(tag).digest()[:8], "big")


def check(db, postings, mapping, q, truth):
    db.execute("DELETE FROM post")
    db.execute("DELETE FROM pool")
    db.executemany("INSERT INTO post VALUES (?,?,?)", postings)
    db.executemany("INSERT INTO pool VALUES (?,?)", mapping)
    groups = db.execute("""
        SELECT p.line, COUNT(m.sector) FROM post AS p
        LEFT JOIN pool AS m ON p.alias=m.alias
        GROUP BY p.line ORDER BY p.line
    """).fetchall()
    totals = db.execute("""
        SELECT m.sector, SUM(p.amount) FROM post AS p
        JOIN pool AS m ON p.alias=m.alias
        GROUP BY m.sector ORDER BY m.sector
    """).fetchall()
    require([r[0] for r in groups] == list(range(24)), "line identity")
    require(totals == list(enumerate(truth)), "pool totals")
    counts = [n for _, n in groups]
    multiplicity = Counter(alias for alias, _ in mapping)
    direct = [multiplicity[alias] for _, alias, _ in sorted(postings)]
    require(counts == direct, "SQL and direct counts disagree")
    require(sum(counts) == 24 and len(totals) == q, "coarse controls")
    return counts


def main():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE post(line INTEGER PRIMARY KEY, alias TEXT UNIQUE, amount INTEGER);
        CREATE TABLE pool(alias TEXT, sector INTEGER NOT NULL);
    """)
    digest = sha256()
    valid = caught = 0
    for seed in range(512):
        ids = list(range(24))
        amounts = [number(seed, "value", i) % 1999999 - 999999 for i in ids]
        pair = 4 * (seed % 6)
        amounts[pair + 1] = amounts[pair]  # Matched amount in the same pool.
        for q in (3, 6):
            sector = [i * q // 24 for i in ids]
            truth = [
                sum(v for j, v in enumerate(amounts) if sector[j] == s)
                for s in range(q)
            ]
            for face in ("plain", "permuted"):
                order = (
                    ids
                    if face == "plain"
                    else sorted(ids, key=lambda i: number(seed, "alias", i))
                )
                aliases = [f"{face[0]}{n:02d}" for n in order]
                postings = [(i, aliases[i], amounts[i]) for i in ids]
                postings.sort(key=lambda r: number(seed, face, r[0]))
                mapping = list(zip(aliases, sector))
                normal = check(db, postings, mapping, q, truth)
                require(normal == [1] * 24, "false alarm")
                valid += 1
                # Duplicate one mapping and drop its neighbour. Overall join
                # count, sector totals, and the regime-independent checksum agree.
                mapping[pair + 1] = mapping[pair]
                broken = check(db, postings, mapping, q, truth)
                expected = [1] * 24
                expected[pair : pair + 2] = [2, 0]
                require(broken == expected, "wrong or undetected corruption")
                caught += 1
                digest.update(
                    f"{seed}/{q}/{face}/{postings}/{truth}/{normal}/{broken}\n".encode(
                        "ascii"
                    )
                )
    db.close()
    print(f"seeds=512 clean={valid} detected={caught} false_alarms=0")
    print("sha256=" + digest.hexdigest())


if __name__ == "__main__":
    main()

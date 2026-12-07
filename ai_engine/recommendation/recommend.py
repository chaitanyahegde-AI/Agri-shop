"""
Content-based product recommendation.

Each product becomes a feature vector:
    [category one-hot | crop name one-hot | location one-hot | quality | normalised price]
The customer's profile = weighted average of products they bought (weight 3)
and viewed (weight 1). Products are ranked by cosine similarity to the profile.
"""
import numpy as np

QUALITY_SCORE = {"A": 1.0, "B": 0.6, "C": 0.3, "Organic": 1.0}


def _vectorise(products):
    cats = sorted({p["category"] for p in products})
    names = sorted({p["name"].split()[-1].lower() for p in products})
    locs = sorted({p["location"] for p in products})
    prices = np.array([p["price"] for p in products], dtype=float)
    pmin, pmax = prices.min(), prices.max()
    vecs = []
    for p in products:
        v = [1.0 if p["category"] == c else 0.0 for c in cats]
        v += [2.0 if p["name"].split()[-1].lower() == n else 0.0 for n in names]   # crop match weighs more
        v += [0.7 if p["location"] == l else 0.0 for l in locs]
        v.append(QUALITY_SCORE.get(p["quality"], 0.5))
        v.append((p["price"] - pmin) / (pmax - pmin + 1e-9))
        vecs.append(v)
    return np.array(vecs)


def recommend(products, purchased_ids, viewed_ids, top_n=8):
    """products: list of dicts {id, name, category, location, quality, price}"""
    if not products:
        return []
    X = _vectorise(products)
    idx = {p["id"]: i for i, p in enumerate(products)}
    weights = np.zeros(len(products))
    for pid in purchased_ids:
        if pid in idx:
            weights[idx[pid]] += 3
    for pid in viewed_ids:
        if pid in idx:
            weights[idx[pid]] += 1
    if weights.sum() == 0:
        # new customer: recommend best quality / freshest (cold start)
        ranked = sorted(products, key=lambda p: (-QUALITY_SCORE.get(p["quality"], 0.5), p["price"]))
        return [(p["id"], 0.0, "Popular fresh produce") for p in ranked[:top_n]]
    profile = (weights[:, None] * X).sum(axis=0) / weights.sum()
    sims = X @ profile / (np.linalg.norm(X, axis=1) * np.linalg.norm(profile) + 1e-9)
    order = np.argsort(-sims)
    out = []
    for i in order:
        reason = "Similar to items you bought" if weights[i] == 0 else "Buy again"
        out.append((products[i]["id"], round(float(sims[i]), 3), reason))
        if len(out) >= top_n:
            break
    return out

"""Result calculation for every dashboard visualisation.

Computed once per dataset version by the pipeline and stored in the database;
HTTP requests only read the stored document.
"""
import numpy as np
import pandas as pd

from .cleaning import MACROS

SCATTER_SAMPLE = 600


def _r(x, nd=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


def kmeans(points: np.ndarray, k: int = 3, iterations: int = 100, seed: int = 42):
    """Small deterministic k-means (k-means++ init) so we avoid a scikit-learn dependency."""
    rng = np.random.default_rng(seed)
    n = len(points)
    k = max(1, min(k, n))
    centroids = [points[rng.integers(n)]]
    for _ in range(1, k):
        d2 = np.min(((points[:, None, :] - np.array(centroids)[None, :, :]) ** 2).sum(-1), axis=1)
        probs = d2 / d2.sum() if d2.sum() > 0 else np.full(n, 1 / n)
        centroids.append(points[rng.choice(n, p=probs)])
    centroids = np.array(centroids, dtype=float)
    labels = np.zeros(n, dtype=int)
    for _ in range(iterations):
        dist = ((points[:, None, :] - centroids[None, :, :]) ** 2).sum(-1)
        new_labels = dist.argmin(axis=1)
        new_centroids = np.array([
            points[new_labels == i].mean(axis=0) if np.any(new_labels == i) else centroids[i]
            for i in range(k)])
        if np.array_equal(new_labels, labels) and np.allclose(new_centroids, centroids):
            break
        labels, centroids = new_labels, new_centroids
    return labels, centroids


def _cluster_name(z):
    """Name a cluster from its standardised centroid, e.g. 'High-protein, low-carb'."""
    names = ["protein", "carb", "fat"]
    hi, lo = int(np.argmax(z)), int(np.argmin(z))
    return f"High-{names[hi]}, low-{names[lo]}"


def compute_clusters(df: pd.DataFrame, k: int = 3):
    values = df[MACROS].to_numpy(dtype=float)
    mean, std = values.mean(axis=0), values.std(axis=0)
    std[std == 0] = 1
    labels, centroids_z = kmeans((values - mean) / std, k=k)
    centroids = centroids_z * std + mean
    clusters = []
    for i, c in enumerate(centroids):
        members = df[labels == i]
        clusters.append({
            "cluster": i,
            "label": _cluster_name(centroids_z[i]),
            "size": int(len(members)),
            "centroid": {m: _r(v) for m, v in zip(MACROS, c)},
            "diet_breakdown": {str(k_): int(v) for k_, v in members["diet_type"].value_counts().items()},
            "examples": members["recipe_name"].head(5).tolist(),
        })
    # Assign readable unique names when two clusters share a label.
    seen = {}
    for c in clusters:
        seen[c["label"]] = seen.get(c["label"], 0) + 1
        if seen[c["label"]] > 1:
            c["label"] = f'{c["label"]} #{seen[c["label"]]}'
    return clusters, labels


def compute_insights(df: pd.DataFrame) -> dict:
    by_diet = df.groupby("diet_type")
    averages = by_diet[MACROS + ["calories"]].mean().round(2)
    diets = sorted(df["diet_type"].unique().tolist())

    bar = {
        "labels": diets,
        "protein": [_r(averages.loc[d, "protein"]) for d in diets],
        "carbs": [_r(averages.loc[d, "carbs"]) for d in diets],
        "fat": [_r(averages.loc[d, "fat"]) for d in diets],
        "calories": [_r(averages.loc[d, "calories"]) for d in diets],
    }

    counts = df["diet_type"].value_counts()
    pie = {"labels": diets, "counts": [int(counts.get(d, 0)) for d in diets]}

    sample = df.sample(n=min(SCATTER_SAMPLE, len(df)), random_state=7) if len(df) else df
    scatter = [{"x": _r(r.protein), "y": _r(r.carbs), "diet": r.diet_type, "name": r.recipe_name}
               for r in sample.itertuples()]

    corr_cols = MACROS + ["calories"]
    corr = df[corr_cols].corr().fillna(0).round(3)
    heatmap = {"labels": corr_cols, "matrix": corr.values.tolist()}

    top_protein = {
        d: g.nlargest(5, "protein")[["recipe_name", "cuisine_type", "protein"]].to_dict("records")
        for d, g in by_diet}
    common_cuisine = {d: str(g["cuisine_type"].mode().iat[0]) if len(g) else None for d, g in by_diet}

    clusters, _ = compute_clusters(df) if len(df) >= 3 else ([], None)

    return {
        "summary": {
            "total_recipes": int(len(df)),
            "diet_types": len(diets),
            "cuisines": int(df["cuisine_type"].nunique()),
            "avg_calories": _r(df["calories"].mean()),
        },
        "diets": diets,
        "cuisines": sorted(df["cuisine_type"].unique().tolist()),
        "bar": bar,
        "pie": pie,
        "scatter": scatter,
        "heatmap": heatmap,
        "top_protein": top_protein,
        "common_cuisine": common_cuisine,
        "clusters": clusters,
    }

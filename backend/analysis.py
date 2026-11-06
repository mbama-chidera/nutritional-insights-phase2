"""Cloud-independent calculation layer; shared by the function and local tests."""
import csv
import io
import math
from collections import Counter
from statistics import mean

MACROS = {"protein": "Protein(g)", "carbs": "Carbs(g)", "fat": "Fat(g)"}


def clean_dataset(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    reader.fieldnames = [name.strip() for name in (reader.fieldnames or [])]
    required = {"Diet_type", "Recipe_name", "Cuisine_type", *MACROS.values()}
    if not required.issubset(reader.fieldnames):
        raise ValueError("Dataset is missing required columns")
    rows, valid, imputed = [], {key: [] for key in MACROS}, Counter()
    for source in reader:
        row = {"diet": (source["Diet_type"] or "unknown").strip().lower() or "unknown",
               "name": (source["Recipe_name"] or "Unnamed recipe").strip(),
               "cuisine": (source["Cuisine_type"] or "unknown").strip().lower() or "unknown"}
        for key, column in MACROS.items():
            try:
                value = float(source[column])
                if not math.isfinite(value) or value < 0:
                    raise ValueError()
                valid[key].append(value)
            except (ValueError, TypeError):
                value = None
                imputed[key] += 1
            row[key] = value
        rows.append(row)
    if not rows or any(not values for values in valid.values()):
        raise ValueError("Dataset has no usable nutrient values")
    means = {key: mean(values) for key, values in valid.items()}
    for row in rows:
        for key in MACROS:
            if row[key] is None:
                row[key] = means[key]
    return rows, {key: imputed[key] for key in MACROS}


def summarize(rows, imputed, diet="all", search="", page=1, page_size=10):
    diets = sorted({row["diet"] for row in rows})
    if diet != "all" and diet not in diets:
        raise ValueError("Choose a valid diet type")
    selected = [r for r in rows if (diet == "all" or r["diet"] == diet)
                and (not search or search.casefold() in (r["name"] + " " + r["cuisine"]).casefold())]
    groups = {name: [r for r in selected if r["diet"] == name] for name in diets}
    averages = [{"diet": name, "count": len(group),
                 **{key: round(mean(r[key] for r in group), 6) for key in MACROS}}
                for name, group in groups.items() if group]
    top = [r for group in groups.values() for r in sorted(group, key=lambda r: -r["protein"])[:5]]
    pages = max(1, math.ceil(len(selected) / page_size))
    page = min(max(1, page), pages)
    start = (page - 1) * page_size
    return {"available_diets": diets, "filters": {"diet": diet, "search": search},
            "summary": {"total_recipes": len(rows), "matching_recipes": len(selected),
                        "diet_count": len(averages), "imputed_values": imputed,
                        "units": "grams per complete recipe; serving sizes unavailable"},
            "charts": {"averages": averages, "distribution": [{"diet": a["diet"], "count": a["count"]} for a in averages],
                       "top_protein": top},
            "recipes": selected[start:start + page_size],
            "pagination": {"page": page, "page_size": page_size, "pages": pages, "total": len(selected)}}

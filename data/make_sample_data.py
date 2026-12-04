"""Generate SAMPLE All_Diets.csv files (v1 and v2) with the same columns as the
Kaggle "Diets" dataset used in Phase 1/2. Replace with your real All_Diets.csv
for the final demo; v2 is produced by applying a few edits to v1 so you can show
the pipeline reprocessing exactly once.

    python data/make_sample_data.py                # sample v1 + v2
    python data/make_sample_data.py --from REAL.csv  # v2 derived from your real file
"""
import argparse
import random
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DIETS = {  # (protein, carbs, fat) typical grams per recipe
    "paleo": (95, 60, 70), "vegan": (40, 150, 35), "keto": (90, 25, 110),
    "mediterranean": (70, 110, 55), "dash": (65, 130, 40)}
CUISINES = ["american", "mediterranean", "italian", "french", "mexican", "asian", "indian",
            "middle eastern", "british", "south east asian", "eastern europe", "nordic"]
ADJ = ["Roasted", "Grilled", "Spicy", "Creamy", "Herbed", "Smoky", "Lemon", "Garlic", "Crispy",
       "Slow-Cooked", "Zesty", "Honey", "Charred", "Rustic", "Fresh"]
MAIN = {"paleo": ["Chicken", "Beef", "Salmon", "Pork", "Sweet Potato", "Turkey", "Shrimp"],
        "vegan": ["Tofu", "Chickpea", "Lentil", "Quinoa", "Tempeh", "Black Bean", "Mushroom"],
        "keto": ["Bacon", "Salmon", "Avocado", "Cheese", "Steak", "Chicken Thigh", "Egg"],
        "mediterranean": ["Feta", "Lamb", "Sardine", "Eggplant", "Chickpea", "Cod", "Olive"],
        "dash": ["Oatmeal", "Turkey", "Spinach", "Brown Rice", "Cod", "Bean", "Yogurt"]}
DISH = ["Salad", "Bowl", "Stew", "Skillet", "Wraps", "Curry", "Soup", "Bake", "Stir-Fry",
        "Tacos", "Casserole", "Burgers", "Frittata", "Kebabs", "Pasta"]


def make_v1(n=1800, seed=11):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        diet = rng.choice(list(DIETS))
        p, c, f = DIETS[diet]
        rows.append({
            "Diet_type": diet,
            "Recipe_name": f"{rng.choice(ADJ)} {rng.choice(MAIN[diet])} {rng.choice(DISH)}",
            "Cuisine_type": rng.choice(CUISINES),
            "Protein(g)": round(max(0, rng.gauss(p, p * 0.45)), 2),
            "Carbs(g)": round(max(0, rng.gauss(c, c * 0.45)), 2),
            "Fat(g)": round(max(0, rng.gauss(f, f * 0.45)), 2),
            "Extraction_day": "2022-10-16",
            "Extraction_time": f"{rng.randint(10, 23):02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}",
        })
    df = pd.DataFrame(rows)
    # Messiness that the cleaning step must handle.
    for col in ("Protein(g)", "Carbs(g)", "Fat(g)"):
        df.loc[df.sample(frac=0.02, random_state=len(col)).index, col] = None
    df["Fat(g)"] = df["Fat(g)"].astype(object)
    df.loc[df.sample(n=10, random_state=3).index, "Fat(g)"] = "n/a"
    df.loc[df.sample(n=15, random_state=4).index, "Diet_type"] = df["Diet_type"].str.upper()
    df.loc[df.sample(n=15, random_state=5).index, "Recipe_name"] = "  " + df["Recipe_name"] + "  "
    df = pd.concat([df, df.sample(n=40, random_state=6)], ignore_index=True)  # duplicates
    return df


def make_v2(v1: pd.DataFrame, seed=22):
    """Version 2: some recipes removed, values corrected, new recipes added."""
    rng = random.Random(seed)
    df = v1.drop(v1.sample(n=min(100, len(v1) // 10), random_state=seed).index).copy()
    idx = df.sample(frac=0.05, random_state=seed).index
    df.loc[idx, "Protein(g)"] = pd.to_numeric(df.loc[idx, "Protein(g)"], errors="coerce") * 1.2
    new = []
    for i in range(150):
        diet = rng.choice(["keto", "vegan"])
        p, c, f = DIETS[diet]
        new.append({"Diet_type": diet, "Recipe_name": f"V2 New {rng.choice(MAIN[diet])} {rng.choice(DISH)} #{i}",
                    "Cuisine_type": rng.choice(CUISINES),
                    "Protein(g)": round(rng.gauss(p, 10), 2), "Carbs(g)": round(abs(rng.gauss(c, 10)), 2),
                    "Fat(g)": round(abs(rng.gauss(f, 10)), 2), "Extraction_day": "2024-01-01",
                    "Extraction_time": "12:00:00"})
    return pd.concat([df, pd.DataFrame(new)], ignore_index=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="source", help="real All_Diets.csv to derive v2 from")
    args = ap.parse_args()
    v1 = pd.read_csv(args.source) if args.source else make_v1()
    v1.to_csv(HERE / "All_Diets.csv", index=False)
    v1.to_csv(HERE / "All_Diets_v1.csv", index=False)
    make_v2(v1).to_csv(HERE / "All_Diets_v2.csv", index=False)
    print("Wrote All_Diets.csv, All_Diets_v1.csv, All_Diets_v2.csv in", HERE)

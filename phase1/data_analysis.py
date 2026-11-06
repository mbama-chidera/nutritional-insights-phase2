"""Task 1: run with python3 data_analysis.py --csv All_Diets.csv."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

MACROS = ["Protein(g)", "Carbs(g)", "Fat(g)"]


def analyze(csv_path, output):
    output.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(csv_path)
    df.columns = df.columns.str.strip()
    required = ["Diet_type", "Recipe_name", "Cuisine_type", *MACROS]
    missing_columns = set(required) - set(df.columns)
    if missing_columns:
        raise ValueError(f"Missing columns: {sorted(missing_columns)}")
    for column in ["Diet_type", "Cuisine_type"]:
        df[column] = df[column].astype("string").str.strip().str.lower()
        df[column] = df[column].replace("", pd.NA).fillna("unknown")
    df["Recipe_name"] = df["Recipe_name"].fillna("Unnamed recipe")
    for column in MACROS:
        df[column] = pd.to_numeric(df[column], errors="coerce")
        df.loc[~np.isfinite(df[column]) | (df[column] < 0), column] = np.nan
    missing = df[MACROS].isna().sum()
    means = df[MACROS].mean()
    if means.isna().any():
        raise ValueError("Cannot impute a macronutrient column with no valid values.")
    df[MACROS] = df[MACROS].fillna(means)
    # A zero denominator makes a ratio undefined; retain it as NaN, never infinity.
    df["Protein_to_Carbs_ratio"] = df["Protein(g)"] / df["Carbs(g)"].replace(0, np.nan)
    df["Carbs_to_Fat_ratio"] = df["Carbs(g)"] / df["Fat(g)"].replace(0, np.nan)
    averages = df.groupby("Diet_type")[MACROS].mean()
    top = df.sort_values("Protein(g)", ascending=False, kind="stable").groupby("Diet_type", sort=True).head(5)
    cuisines = df.groupby(["Diet_type", "Cuisine_type"]).size().rename("Recipe_count").reset_index()
    common = cuisines[cuisines["Recipe_count"].eq(cuisines.groupby("Diet_type")["Recipe_count"].transform("max"))]
    protein_stats = df.groupby("Diet_type")["Protein(g)"].agg(["mean", "sum", "max"])
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    report = [f"TASK 1 — DATASET ANALYSIS | {stamp}", f"Input: {csv_path}", f"Recipes: {len(df):,}",
              "Missing/invalid macro values imputed with column means:", missing.to_string(),
              "\nAverage macronutrients (grams per recipe):", averages.round(2).to_string(),
              f"\nHighest average protein: {protein_stats['mean'].idxmax()}",
              f"Highest total protein: {protein_stats['sum'].idxmax()}",
              f"Highest individual-recipe protein diet: {protein_stats['max'].idxmax()}",
              "\nMost common cuisines (including ties):", common.to_string(index=False),
              "\nTop five protein-rich recipes per diet:",
              top[["Diet_type", "Recipe_name", "Cuisine_type", "Protein(g)"]].to_string(index=False),
              "\nRatio preview (zero denominators are undefined):",
              df[["Recipe_name", "Protein_to_Carbs_ratio", "Carbs_to_Fat_ratio"]].head().round(3).to_string(index=False),
              "\nValues describe recipes; serving sizes are not supplied."]
    text = "\n".join(report)
    print(text)
    (output / "analysis_results.txt").write_text(text, encoding="utf-8")
    df.to_csv(output / "cleaned_recipes_with_ratios.csv", index=False)
    averages.to_csv(output / "average_macronutrients.csv")
    top.to_csv(output / "top_5_protein_recipes.csv", index=False)
    common.to_csv(output / "most_common_cuisines.csv", index=False)
    protein_stats.to_csv(output / "protein_comparison.csv")
    sns.set_theme(style="whitegrid")

    def save(fig, filename):
        fig.text(0.01, 0.015, f"Task 1 | Generated: {stamp} | Grams per recipe; serving sizes unavailable", fontsize=9)
        fig.tight_layout(rect=(0, 0.055, 1, 1))
        fig.savefig(output / filename, dpi=160)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 6))
    averages.rename(columns={c: c.replace("(g)", "") for c in MACROS}).plot.bar(ax=ax, rot=0)
    ax.set(title="Average macronutrients by diet", xlabel="Diet type", ylabel="Average grams per recipe")
    save(fig, "average_macronutrients_bar.png")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(averages, annot=True, fmt=".2f", cmap="YlGnBu", ax=ax, cbar_kws={"label": "Average grams per recipe"})
    ax.set(title="Macronutrient averages across diets", xlabel="Macronutrient", ylabel="Diet type")
    save(fig, "macronutrients_heatmap.png")
    fig, ax = plt.subplots(figsize=(13, 7))
    sns.scatterplot(data=top, x="Cuisine_type", y="Protein(g)", hue="Diet_type", style="Diet_type", s=110, ax=ax)
    ax.tick_params(axis="x", rotation=30)
    ax.set(title="Top five protein-rich recipes per diet, by cuisine", xlabel="Cuisine", ylabel="Protein (grams per recipe)")
    ax.legend(title="Diet", bbox_to_anchor=(1.02, 1), loc="upper left")
    save(fig, "top_protein_scatter.png")
    print(f"\nResults and three charts saved to: {output.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=Path("All_Diets.csv"))
    parser.add_argument("--output", type=Path, default=Path("task1_outputs"))
    args = parser.parse_args()
    analyze(args.csv, args.output)

"""Nettoie les colonnes texte puis correle uniquement les colonnes utiles.
Usage : python correlation_v2.py master_environmental_dataset.csv
"""
import sys
import pandas as pd

path = sys.argv[1] if len(sys.argv) > 1 else "master_environmental_dataset.csv"
TARGET = "Mean Combined Carbon (gCO2e)"
TEXT = ["SnapshotDate", "Model", "API ID", "Company", "Size", "Hardware", "Host", "length", "ContextWindow"]
EMPTY = {"", "-", "--", "—", "N/A", "n/a", "NA", "nan", "None"}

df = pd.read_csv(path, low_memory=False)
df.columns = df.columns.str.strip()

print("Valeurs non reconnues apres nettoyage (exemples) :")
for col in df.columns.difference(TEXT):
    if pd.api.types.is_numeric_dtype(df[col]):
        continue
    raw = df[col].astype("string").str.strip()
    raw = raw.mask(raw.isin(EMPTY))
    txt = raw.str.replace("%", "", regex=False).str.strip()
    # virgule des milliers uniquement : 1,234 ou 12,345.6
    thousands = txt.str.fullmatch(r"[1-9]\d{0,2}(,\d{3})+(\.\d+)?").fillna(False).astype(bool)
    txt = txt.mask(thousands, txt.str.replace(",", "", regex=False))
    val = pd.to_numeric(txt, errors="coerce")
    bad = raw[val.isna() & raw.notna()]
    if len(bad):
        print(f"  {col} : {len(bad)} -> {list(bad.unique()[:4])}")
    pct = raw.str.endswith("%").fillna(False).astype(bool)
    if pct.any() and pct.sum() < raw.notna().sum():
        print(f"  ATTENTION {col} : melange de valeurs avec et sans %")
    df[col] = val.astype("float64")

df.to_csv("data_propre.csv", index=False)

print("\n% rempli par benchmark (toutes les lignes)")
derived = ("Equiv", "Billion", "Std ", "Mean Min", "Mean Max", "Mean Combined", "P5", "P25", "P75", "P95")
useful = [c for c in df.columns if c not in TEXT and not any(s in c for s in derived)]
print((df[useful].notna().mean() * 100).round(1).sort_values().to_string())

sample = df.sample(min(1000, len(df)), random_state=42)
cols = [c for c in useful if sample[c].notna().sum() >= 100 and sample[c].nunique() > 1]
corr = sample[cols + [TARGET]].corr(method="spearman", min_periods=100)
rank = corr[TARGET].drop(TARGET).dropna().sort_values(key=abs, ascending=False)
# (corrélations affichées seulement, pas de fichier écrit)
print(f"\nCorrelations avec {TARGET}")
print(rank.round(2).to_string())

import pandas as pd, pathlib

df = pd.read_csv("data/fingerprints/fingerprint_vectors.csv")
rows = [("pH", "ph", "{:.2f}"),
        ("Dissolved oxygen (mg/L)", "dissolved_oxygen", "{:.2f}"),
        ("BOD (mg/L)", "bod", "{:.2f}"),
        ("Conductivity ($\\mu$mhos/cm)", "conductivity", "{:.0f}"),
        ("Nitrate (mg/L)", "nitrate", "{:.2f}"),
        ("Fecal coliform (MPN/100\\,ml)", "fecal_coliform", "{:.0f}"),
        ("Total coliform (MPN/100\\,ml)", "total_coliform", "{:.0f}"),
        ("Temperature ($^{\\circ}$C)", "temperature", "{:.1f}")]

lines = [
    "\\begin{table}[!t]",
    "\\caption{Summary of Cleaned Midpoint Values}",
    "\\label{tab:dataset_summary}",
    "\\centering",
    "\\footnotesize",
    "\\setlength{\\tabcolsep}{4pt}",
    "\\renewcommand{\\arraystretch}{1.05}",
    "\\begin{tabular}{|l|r|r|r|}",
    "\\hline",
    "\\textbf{Parameter} & \\textbf{Min} & \\textbf{Median} & \\textbf{Max} \\\\",
    "\\hline",
]
for name, col, f in rows:
    s = df[col]
    lines.append(f"{name} & {f.format(s.min())} & {f.format(s.median())} & {f.format(s.max())} \\\\ \\hline")
lines += ["\\end{tabular}", "\\end{table}"]

pathlib.Path("results").mkdir(exist_ok=True)
pathlib.Path("results/table1.tex").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
"""Figure 5.1 of the second report, drawn from runs/*_fig5_1_curve.csv and *_bands.json."""
import csv, json, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

curve_csv, bands_json, out_stem = sys.argv[1:4]
for f in ("/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyretermes-regular.otf",
          "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyretermes-bold.otf",
          "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyretermes-italic.otf"):
    try: fm.fontManager.addfont(f)
    except Exception: pass
plt.rcParams.update({"font.family": "TeX Gyre Termes", "font.size": 11, "axes.linewidth": 0.8,
                     "mathtext.fontset": "stix", "savefig.dpi": 300})
rows = list(csv.DictReader(open(curve_csv)))
d = [float(r["days"]) for r in rows]; m = [float(r["margin_kg"]) for r in rows]
band = next(r for r in json.load(open(bands_json))["results"] if r["fluid"] == "Hydrogen" and r["closure"] == "hom")
a, b, s = band["first_days_tol0"], band["last_days_tol0"], band["t_star_fair_search_days"]

fig, ax = plt.subplots(figsize=(6.5, 3.1))
ax.axvspan(a, b, color="0.90", zorder=0, lw=0)
ax.axhline(0, color="0.35", lw=0.8, zorder=1)
ax.axvline(s, color="0.35", lw=0.9, ls=(0, (4, 3)), zorder=1)
ax.plot(d, m, color="#1f4e8c", lw=1.6, zorder=2)
ax.set_xlim(min(d), max(d)); ax.set_ylim(-3, 12.5)
ax.set_xlabel("Mission duration [days]")
ax.set_ylabel("Mass saved by a cooler [kg]")
ax.text((a + b) / 2, 11.6, "lighter design alternates", ha="center", va="center", color="0.25")
ax.text(a + 2, 11.6, f"{a:.1f} d", ha="left", va="center", color="0.25")
ax.text(b - 2, 11.6, f"{b:.1f} d", ha="right", va="center", color="0.25")
ax.text(s - 2, -2.1, f"current search: {s:.1f} d", ha="right", va="center", color="0.25")
ax.text(100, -1.0, "zero: no cooler is best", ha="left", va="center", color="0.25")
sec = ax.secondary_yaxis("right", functions=(lambda kg: kg * 2.20462, lambda lb: lb / 2.20462))
sec.set_ylabel("[lb]")
for sp in ("top",): ax.spines[sp].set_visible(False)
fig.tight_layout()
fig.savefig(out_stem + ".pdf"); fig.savefig(out_stem + ".png")
print("max saved inside band:", max(v for x, v in zip(d, m) if a <= x <= b))

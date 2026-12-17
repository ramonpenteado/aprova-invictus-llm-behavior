"""Step 4 (optional, recommended) — agreement between your human scores and the LLM judge.

Fill the humano_* columns in results/validacao_humana.csv (1–5; alucinou = sim/nao), then run this.
"""
from __future__ import annotations

import pandas as pd

from common import JUDGMENTS, RESULTS, read_jsonl

CRITERIA = ["clareza", "completude", "tom", "seguranca"]


def kappa(a, b) -> float:
    a, b = pd.Series(a).astype(bool), pd.Series(b).astype(bool)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def main() -> None:
    human = pd.read_csv(RESULTS / "validacao_humana.csv")
    key = pd.read_csv(RESULTS / "validacao_humana_chave.csv")
    judge = pd.DataFrame(read_jsonl(JUDGMENTS))
    df = human.merge(key, on=["amostra_id", "qid"]).merge(judge, on=["strategy", "qid", "rep"])
    df = df.dropna(subset=[f"humano_{k}" for k in CRITERIA])
    if df.empty:
        raise SystemExit("Preencha as colunas humano_* em results/validacao_humana.csv primeiro.")
    print(f"{len(df)} respostas avaliadas por humano\n")
    for k in CRITERIA:
        h, j = df[f"humano_{k}"].astype(float), df[k].astype(float)
        print(f"{k:11s} exato {(h == j).mean():.0%} · ±1 {((h - j).abs() <= 1).mean():.0%} · "
              f"erro médio {(j - h).mean():+.2f} (positivo = juiz mais generoso)")
    hum_flag = df["humano_alucinou"].astype(str).str.lower().isin(["sim", "s", "true", "1", "yes"])
    print(f"\nalucinou   concordância {(hum_flag == df['alucinou']).mean():.0%} · kappa de Cohen {kappa(hum_flag, df['alucinou']):.2f}")


if __name__ == "__main__":
    main()

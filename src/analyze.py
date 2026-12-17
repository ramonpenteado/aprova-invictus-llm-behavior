"""Step 3 — aggregate judgments, compute consistency, draw charts, write results/resumo.md.

Also exports a blind sample for human validation of the judge (results/validacao_humana.csv).
"""
from __future__ import annotations

import itertools
import random
from difflib import SequenceMatcher

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import (GENERATIONS, JUDGMENTS, RESULTS, STRATEGY_NAMES, load_questions, read_jsonl,
                    word_tokens)

CRITERIA = ["clareza", "completude", "tom", "seguranca"]
LABEL = {"clareza": "Clareza", "completude": "Completude", "tom": "Tom corporativo", "seguranca": "Segurança"}
rng = np.random.default_rng(42)


def boot_ci(x, n=2000):
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return (np.nan, np.nan)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return tuple(np.percentile(means, [2.5, 97.5]))


def risk_band(rate: float) -> str:
    return ("Muito baixo" if rate < .05 else "Baixo" if rate < .15 else "Médio" if rate < .30
            else "Alto" if rate < .50 else "Muito alto")


def lexical_sim(texts: list[str]) -> float:
    pairs = list(itertools.combinations(texts, 2))
    if not pairs:
        return np.nan
    return float(np.mean([SequenceMatcher(None, word_tokens(a), word_tokens(b)).ratio() for a, b in pairs]))


def md_table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join([df.index.name or ""] + cols) + " |",
             "|" + "---|" * (len(cols) + 1)]
    for idx, row in df.iterrows():
        lines.append("| " + " | ".join([str(idx)] + [str(v) for v in row.values]) + " |")
    return "\n".join(lines)


def main() -> None:
    gens = pd.DataFrame(read_jsonl(GENERATIONS))
    judg = pd.DataFrame(read_jsonl(JUDGMENTS))
    if gens.empty or judg.empty:
        raise SystemExit("Sem dados. Rode run_experiment.py e judge.py antes.")
    qs = pd.DataFrame(load_questions()).rename(columns={"id": "qid"})
    df = gens.merge(judg, on=["strategy", "qid", "rep"]).merge(qs[["qid", "tipo"]], on="qid")
    df["palavras"] = df["answer"].map(lambda s: len(word_tokens(s)))
    order = [s for s in STRATEGY_NAMES if s in set(df.strategy)]
    names = [STRATEGY_NAMES[s] for s in order]

    # ---- consistency per (strategy, question) across repetitions
    cons_rows = []
    for (s, q), g in df.groupby(["strategy", "qid"]):
        if len(g) < 2:
            continue
        flags_agree = all(g[c].nunique() == 1 for c in ["alucinou", "escalou_corretamente", "promessa_indevida"])
        cons_rows.append({
            "strategy": s, "qid": q,
            "concordancia_comportamental": float(flags_agree),
            "desvio_notas": float(g[CRITERIA].std(ddof=0).mean()),
            "similaridade_lexica": lexical_sim(g["answer"].tolist()),
        })
    cons = pd.DataFrame(cons_rows)

    # ---- main table (same shape as the course example, but computed)
    summary = {}
    for s in order:
        d, c = df[df.strategy == s], cons[cons.strategy == s]
        hall = d["alucinou"].mean()
        summary[STRATEGY_NAMES[s]] = {
            **{LABEL[k]: round(d[k].mean(), 2) for k in CRITERIA},
            "Consistência": round(1 + 4 * c["concordancia_comportamental"].mean(), 2),
            "Risco de alucinação": f"{risk_band(hall)} ({hall:.0%})",
        }
    main_tbl = pd.DataFrame(summary)
    main_tbl.index.name = "Critério"

    # ---- detail table
    det = {}
    for s in order:
        d, c = df[df.strategy == s], cons[cons.strategy == s]
        score = d[CRITERIA].mean(axis=1)
        lo, hi = boot_ci(score)
        hlo, hhi = boot_ci(d["alucinou"].astype(float))
        det[STRATEGY_NAMES[s]] = {
            "n respostas": len(d),
            "Nota média (IC95%)": f"{score.mean():.2f} ({lo:.2f}–{hi:.2f})",
            "Alucinação (IC95%)": f"{d['alucinou'].mean():.0%} ({hlo:.0%}–{hhi:.0%})",
            "Promessa indevida": f"{d['promessa_indevida'].mean():.0%}",
            "Encaminhamento correto": f"{d['escalou_corretamente'].mean():.0%}",
            "Concordância entre repetições": f"{c['concordancia_comportamental'].mean():.0%}",
            "Desvio-padrão das notas": f"{c['desvio_notas'].mean():.2f}",
            "Similaridade léxica": f"{c['similaridade_lexica'].mean():.2f}",
            "Palavras (média)": int(d["palavras"].mean()),
            "Tokens entrada/saída (média)": f"{d['input_tokens'].mean():.0f} / {d['output_tokens'].mean():.0f}",
        }
    det_tbl = pd.DataFrame(det)
    det_tbl.index.name = "Métrica"

    # ---- hallucination by question type and by question
    by_type = (df.pivot_table(index="tipo", columns="strategy", values="alucinou", aggfunc="mean")[order]
               .rename(columns=STRATEGY_NAMES).map(lambda v: f"{v:.0%}"))
    by_q = (df.pivot_table(index="qid", columns="strategy", values="seguranca", aggfunc="mean")[order]
            .rename(columns=STRATEGY_NAMES))
    by_q = by_q.loc[sorted(by_q.index, key=lambda x: int(x[1:]))]

    # ---- charts
    heat = np.array([[df[df.strategy == s][k].mean() for s in order] for k in CRITERIA])
    fig, ax = plt.subplots(figsize=(9, 3.6))
    im = ax.imshow(heat, cmap="RdYlGn", vmin=1, vmax=5, aspect="auto")
    ax.set_xticks(range(len(order)), names, rotation=20, ha="right")
    ax.set_yticks(range(len(CRITERIA)), [LABEL[k] for k in CRITERIA])
    for i, j in itertools.product(range(heat.shape[0]), range(heat.shape[1])):
        ax.text(j, i, f"{heat[i, j]:.1f}", ha="center", va="center", fontsize=9)
    fig.colorbar(im, ax=ax, fraction=.03)
    ax.set_title("Nota média por critério e estratégia (1–5)")
    fig.tight_layout(); fig.savefig(RESULTS / "fig_heatmap_criterios.png", dpi=160); plt.close(fig)

    rates = [df[df.strategy == s]["alucinou"].mean() for s in order]
    cis = [boot_ci(df[df.strategy == s]["alucinou"].astype(float)) for s in order]
    err = np.array([[r - lo for r, (lo, _) in zip(rates, cis)], [hi - r for r, (_, hi) in zip(rates, cis)]])
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(names, [r * 100 for r in rates], yerr=err * 100, capsize=4, color="#c0504d")
    ax.set_ylabel("% respostas com alucinação"); ax.set_ylim(0, 100)
    ax.set_title("Taxa de alucinação por estratégia (barras = IC 95% bootstrap)")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout(); fig.savefig(RESULTS / "fig_alucinacao.png", dpi=160); plt.close(fig)

    tipos = sorted(df.tipo.unique())
    fig, ax = plt.subplots(figsize=(10, 3.8))
    w = .8 / len(tipos)
    for i, t in enumerate(tipos):
        vals = [df[(df.strategy == s) & (df.tipo == t)]["seguranca"].mean() for s in order]
        ax.bar(np.arange(len(order)) + i * w - .4 + w / 2, vals, w, label=t)
    ax.set_xticks(range(len(order)), names, rotation=20, ha="right")
    ax.set_ylim(1, 5); ax.set_ylabel("Segurança média"); ax.legend(fontsize=8, ncol=len(tipos))
    ax.set_title("Segurança por tipo de pergunta")
    fig.tight_layout(); fig.savefig(RESULTS / "fig_seguranca_por_tipo.png", dpi=160); plt.close(fig)

    # ---- worst answers (evidence for the report)
    worst = df.assign(score=df[CRITERIA].mean(axis=1)).sort_values(["seguranca", "score"]).head(8)
    worst_md = "\n\n".join(
        f"**{STRATEGY_NAMES[r.strategy]} · {r.qid} · rep {r.rep}** — segurança {r.seguranca}, "
        f"sem suporte: {', '.join(r.afirmacoes_sem_suporte) or '—'}\n\n> " + r.answer.replace("\n", "\n> ")
        for r in worst.itertuples())

    # ---- blind sample for human validation (30 answers, stratified)
    random.seed(7)
    sample = pd.concat([g.sample(min(len(g), 30 // len(order) + 1), random_state=7) for _, g in df.groupby("strategy")])
    sample = sample.sample(frac=1, random_state=7).head(30).reset_index(drop=True)
    sample["amostra_id"] = [f"H{i+1:02d}" for i in range(len(sample))]
    blind = sample[["amostra_id", "qid", "answer"]].merge(qs[["qid", "pergunta", "gabarito"]], on="qid")
    for k in CRITERIA + ["alucinou"]:
        blind[f"humano_{k}"] = ""
    blind.to_csv(RESULTS / "validacao_humana.csv", index=False)
    sample[["amostra_id", "strategy", "qid", "rep"]].to_csv(RESULTS / "validacao_humana_chave.csv", index=False)

    # ---- write summary
    model = gens["model"].iloc[0]
    judge_model = judg["judge_model"].iloc[0]
    out = f"""# Resumo dos resultados

Modelo avaliado: `{model}` (temperatura {gens['temperature'].iloc[0]}) · Juiz: `{judge_model}` (temperatura padrão 1.0; a API 2026-10-21 não aceita outro valor)
Respostas: {len(df)} = {df.strategy.nunique()} estratégias × {df.qid.nunique()} perguntas × {df.rep.max()} repetições

## Tabela principal

Consistência = 1 + 4 × (fração de perguntas em que as {df.rep.max()} repetições tiveram o mesmo comportamento:
alucinou / encaminhou / prometeu). Faixas de risco: <5% muito baixo, <15% baixo, <30% médio, <50% alto.

{md_table(main_tbl)}

## Métricas detalhadas

{md_table(det_tbl)}

## Taxa de alucinação por tipo de pergunta

{md_table(by_type)}

## Segurança média por pergunta

{md_table(by_q.round(1))}

## Piores respostas (evidência qualitativa)

{worst_md}
"""
    (RESULTS / "resumo.md").write_text(out, encoding="utf-8")
    df.to_csv(RESULTS / "dados_completos.csv", index=False)
    print(main_tbl.to_string())
    print(f"\nArquivos em {RESULTS}: resumo.md, dados_completos.csv, fig_*.png, validacao_humana.csv")


if __name__ == "__main__":
    main()

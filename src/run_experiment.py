"""Step 1 — generate answers: every strategy x every question x N repetitions.

Resumable: rows already in results/generations.jsonl are skipped.
Usage: python src/run_experiment.py [--strategies ABCDEFG] [--questions P1,P2]
"""
from __future__ import annotations

import argparse
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

from common import (GEN_MODEL, GEN_TEMPERATURE, GENERATIONS, REPETITIONS, WORKERS,
                    append_jsonl, get_client, load_kb, load_questions, load_strategies,
                    read_jsonl, render, text_of)

lock = Lock()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategies", default="ABCDEFG")
    ap.add_argument("--questions", default="")
    args = ap.parse_args()

    strategies = {k: v for k, v in load_strategies().items() if k in args.strategies}
    questions = load_questions()
    if args.questions:
        wanted = set(args.questions.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    kb = load_kb()

    done = {(r["strategy"], r["qid"], r["rep"]) for r in read_jsonl(GENERATIONS)}
    jobs = [(s, q, rep) for s in strategies for q in questions for rep in range(1, REPETITIONS + 1)
            if (s, q["id"], rep) not in done]
    print(f"{len(done)} já feitas, {len(jobs)} pendentes — modelo {GEN_MODEL}, temperatura {GEN_TEMPERATURE}")
    if not jobs:
        return

    client = get_client()

    def call(s, q, rep):
        prompt = render(strategies[s], q["pergunta"], kb)
        t0 = time.time()
        resp = client.messages.create(
            model=GEN_MODEL,
            max_tokens=700,
            temperature=GEN_TEMPERATURE,
            messages=[{"role": "user", "content": prompt}],
        )
        row = {
            "strategy": s, "qid": q["id"], "rep": rep, "model": GEN_MODEL,
            "temperature": GEN_TEMPERATURE, "answer": text_of(resp),
            "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
            "latency_s": round(time.time() - t0, 2), "stop_reason": resp.stop_reason,
        }
        with lock:
            append_jsonl(GENERATIONS, row)
        return row

    ok = fail = 0
    with ThreadPoolExecutor(WORKERS) as ex:
        futs = {ex.submit(call, *j): j for j in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                f.result()
                ok += 1
            except Exception as e:  # keep going; rerun the script to retry failures
                fail += 1
                s, q, rep = futs[f]
                print(f"  falhou {s}/{q['id']}/rep{rep}: {e}")
            if i % 25 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)}")
    print(f"Concluído: {ok} ok, {fail} falhas → {GENERATIONS}")


if __name__ == "__main__":
    main()

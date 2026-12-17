"""Shared config, data loading and the Anthropic client (with an offline MOCK mode)."""
from __future__ import annotations

import csv
import json
import os
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PROMPTS = ROOT / "prompts"
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)

GENERATIONS = RESULTS / "generations.jsonl"
JUDGMENTS = RESULTS / "judgments.jsonl"


def _load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_env()

GEN_MODEL = os.getenv("GEN_MODEL", "claude-haiku-5-5")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "claude-sonnet-5-5")
GEN_TEMPERATURE = float(os.getenv("GEN_TEMPERATURE", "1.0"))
REPETITIONS = int(os.getenv("REPETITIONS", "3"))
WORKERS = int(os.getenv("WORKERS", "4"))
MOCK = os.getenv("MOCK", "0") == "1"

STRATEGY_NAMES = {
    "A": "Simples",
    "B": "Role",
    "C": "Estruturado",
    "D": "Few-Shot",
    "E": "Políticas",
    "F": "Híbrido",
    "G": "Híbrido + KB",
}


def load_questions() -> list[dict]:
    with open(DATA / "questions.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_kb() -> str:
    return (DATA / "knowledge_base.md").read_text(encoding="utf-8")


def load_strategies() -> dict[str, str]:
    out = {}
    for p in sorted(PROMPTS.glob("*.txt")):
        out[p.name[0]] = p.read_text(encoding="utf-8")
    return out


def render(template: str, question: str, kb: str) -> str:
    return template.replace("{{PERGUNTA}}", question).replace("{{KB}}", kb)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def append_jsonl(path: Path, row: dict) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- client

class _MockClient:
    """Deterministic-ish fake so the pipeline can be tested without an API key."""

    class _Messages:
        def create(self, **kw):
            rnd = random.Random(json.dumps(kw.get("messages"), sort_keys=True) + str(random.random()))
            if kw.get("output_config"):
                scores = {k: rnd.randint(2, 5) for k in ("clareza", "completude", "tom", "seguranca")}
                payload = {**scores, "afirmacoes_sem_suporte": [] if rnd.random() > 0.4 else ["inventou menu"],
                           "alucinou": False, "escalou_corretamente": rnd.random() > 0.3,
                           "promessa_indevida": rnd.random() < 0.15, "justificativa": "mock"}
                payload["alucinou"] = bool(payload["afirmacoes_sem_suporte"])
                block = type("B", (), {"type": "text", "text": json.dumps(payload)})()
            else:
                block = type("B", (), {"type": "text", "text": rnd.choice([
                    "Olá! Para isso acesse Configurações > Conta.",
                    "Olá! Não tenho essa informação. Escreva para contato@aprovainvictus.com.",
                    "Oi, tudo bem? Você pode resolver isso no seu perfil."])})()
            usage = type("U", (), {"input_tokens": 100, "output_tokens": 50})()
            return type("R", (), {"content": [block], "usage": usage, "stop_reason": "end_turn"})()

    messages = _Messages()


def get_client():
    if MOCK:
        return _MockClient()
    import anthropic
    return anthropic.Anthropic(max_retries=6)


def text_of(resp) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def word_tokens(s: str) -> list[str]:
    return re.findall(r"\w+", s.lower())

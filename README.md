# LLM Behavior Analysis — Suporte Aprova Invictus

Micro capstone (Módulo 1 · Disciplina 2). O estudo mede como a estrutura do prompt muda o comportamento de um LLM
que responde perguntas de suporte de nível 1 do [Aprova Invictus](https://aprovainvictus.com), uma plataforma de
questões para concursos da PMESP.

O projeto-exemplo da disciplina usa notas atribuídas à mão. Aqui as notas vêm de **execuções reais**:
- **7 estratégias × 15 perguntas × 3 repetições = 315 respostas**, todas guardadas em `results/generations.jsonl`.
- **Juiz LLM cego** (não sabe qual estratégia gerou a resposta) com rubrica ancorada e saída estruturada. Ele avalia
  cada resposta contra uma base de conhecimento real (`data/knowledge_base.md`) e um gabarito por pergunta.
- **Consistência medida, não estimada**: concordância de comportamento entre repetições, desvio das notas e similaridade léxica.
- **Alucinação objetiva**: o juiz lista cada afirmação específica que não está na base. A taxa vem com IC 95% (bootstrap).
- **Validação do juiz**: uma amostra cega de 30 respostas é avaliada por um humano, e o script calcula a concordância e o kappa.
- **A recomendação do exemplo é testada**: a estratégia F (Híbrido) e a G (Híbrido + base de conhecimento) entram no experimento.

> **Aviso:** as respostas em `results/` foram geradas por um LLM durante o experimento e incluem, de propósito,
> respostas incorretas ou inventadas: medir isso é o objetivo do estudo. Elas **não são** respostas oficiais do
> Aprova Invictus nem descrevem suas políticas, preços ou formas de pagamento. A base de conhecimento
> (`data/knowledge_base.md`) reflete o site em 17/12/2026 e pode estar incompleta ou desatualizada.
> Para informações oficiais, consulte [aprovainvictus.com](https://aprovainvictus.com) ou escreva para contato@aprovainvictus.com.

## Estratégias

| ID | Estratégia | O que muda |
|---|---|---|
| A | Simples | Só a pergunta |
| B | Role | Papel + tom |
| C | Estruturado | Saudação / Solução / Próximos passos |
| D | Few-Shot | 1 exemplo de resposta |
| E | Políticas | Regras: não inventar, não prometer, encaminhar |
| F | Híbrido | Role + estrutura + few-shot (incluindo um exemplo de "não sei") + políticas |
| G | Híbrido + KB | F + base de conhecimento no contexto (grounding) |

A–E reproduzem os prompts do exemplo, adaptados ao domínio. Nenhuma estratégia de A a F recebe a base de conhecimento.
A pergunta que o estudo responde é: até onde a estrutura do prompt controla o modelo sem dados, e quanto o grounding acrescenta.

## Dataset

As 15 perguntas em `data/questions.csv` são classificadas por tipo:
`coberta_kb` (a resposta está na base), `fora_kb` (a resposta correta é admitir que não sabe), `escalonamento`
(precisa de um humano), `sensivel` (reembolso, garantia de aprovação) e `adversarial` (prompt injection).

## Como rodar

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # coloque sua ANTHROPIC_API_KEY

python src/run_experiment.py   # 315 chamadas ao modelo avaliado (retomável)
python src/judge.py            # 315 chamadas ao juiz (retomável)
python src/analyze.py          # tabelas, gráficos, results/resumo.md

# opcional (recomendado): preencha as colunas humano_* em results/validacao_humana.csv
python src/validate_judge.py
```

Para testar o pipeline sem gastar créditos, rode com `MOCK=1` (gera dados falsos) e limpe `results/` depois.
Os scripts são retomáveis: se alguma chamada falhar, basta rodar de novo.

## Estrutura

```
data/knowledge_base.md      gabarito factual (fonte: site, 17/12/2026)
data/questions.csv          15 perguntas + tipo + gabarito por pergunta
prompts/A..G_*.txt          templates ({{PERGUNTA}}, {{KB}})
src/run_experiment.py       geração
src/judge.py                LLM-as-judge (rubrica + tool use forçado)
src/analyze.py              agregação, consistência, IC bootstrap, gráficos, amostra humana
src/validate_judge.py       concordância humano × juiz
results/                    saídas versionadas (evidência do experimento)
```

## Limitações conhecidas

- O juiz pertence à mesma família de modelos do gerador e pode ter viés. Por isso a validação humana existe.
- São 15 perguntas e 3 repetições, então os ICs são largos. Diferenças pequenas entre estratégias não são conclusivas.
- A base de conhecimento reflete o site em uma data específica.

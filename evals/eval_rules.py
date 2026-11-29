"""
Eval 2 (Part F): 10 rule questions with expected answers.

For each question:
  1. Retrieval: does the expected paragraph come back 1st / in the top 3?
     (keyword-only vs hybrid search - the before/after of step 5c)
  2. Answer: gpt-4.1-mini answers using ONLY the hybrid top-3 paragraphs
  3. Scored with the Azure AI Evaluation SDK:
       Groundedness - is the answer supported by the retrieved paragraphs? (1-5)
       Relevance    - does the answer address the question?               (1-5)
  4. Citation check: does the answer cite the expected paragraph?

Usage:
    .venv\\Scripts\\python evals/eval_rules.py

Output:
    evals/results/rules_results.csv, evals/results/rules_summary.json
"""

import csv
import json
import os
import sys

from azure.ai.evaluation import AzureOpenAIModelConfiguration, GroundednessEvaluator, RelevanceEvaluator
from dotenv import load_dotenv
from openai import AzureOpenAI

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
load_dotenv(os.path.join(ROOT, ".env"))

from kb_search import search_regulations  # noqa: E402

OUT_DIR = os.path.join(ROOT, "evals", "results")
MODEL = os.environ["CHAT_MODEL"]

client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_KEY"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
)

# The evaluators use an LLM as the judge (same deployment)
judge = AzureOpenAIModelConfiguration(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_KEY"],
    azure_deployment=MODEL,
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
)
groundedness = GroundednessEvaluator(judge)
relevance = RelevanceEvaluator(judge)

ANSWER_PROMPT = """Answer the question using ONLY the regulation paragraphs below.
Keep it to 1-3 sentences and cite the paragraph you used, e.g. "(Reg E 12 CFR 1005.11(c)(1))".
If the paragraphs do not answer the question, say so."""


def rank_of(expected, hits):
    for i, h in enumerate(hits, start=1):
        if h["paragraph_id"] == expected:
            return i
    return None


def answer(question, hits):
    context = "\n\n".join(h["text"] for h in hits)
    reply = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": ANSWER_PROMPT},
            {"role": "user", "content": "Paragraphs:\n" + context + "\n\nQuestion: " + question},
        ],
    )
    return reply.choices[0].message.content, context


def main():
    with open(os.path.join(ROOT, "evals", "rules_questions.json"), encoding="utf-8") as f:
        questions = json.load(f)

    results = []
    for q in questions:
        kw = search_regulations(q["question"], top=3, mode="keyword")
        hy = search_regulations(q["question"], top=3, mode="hybrid")
        kw_rank = rank_of(q["expected_paragraph"], kw)
        hy_rank = rank_of(q["expected_paragraph"], hy)

        response, context = answer(q["question"], hy)
        g = groundedness(query=q["question"], context=context, response=response)
        r = relevance(query=q["question"], response=response)

        results.append({
            "id": q["id"],
            "question": q["question"],
            "expected_paragraph": q["expected_paragraph"],
            "keyword_rank": kw_rank or "",
            "hybrid_rank": hy_rank or "",
            "hybrid_top3": " | ".join(h["paragraph_id"] for h in hy),
            "answer": response,
            "cites_expected": q["expected_paragraph"] in response,
            "groundedness": g.get("groundedness"),
            "groundedness_reason": g.get("groundedness_reason", ""),
            "relevance": r.get("relevance"),
            "relevance_reason": r.get("relevance_reason", ""),
            "expected_answer": q["expected_answer"],
        })
        x = results[-1]
        print(f"{q['id']:<4} keyword rank {str(kw_rank or '-'):<2} hybrid rank {str(hy_rank or '-'):<2}"
              f" cites {'Y' if x['cites_expected'] else 'N'}  groundedness {x['groundedness']}  relevance {x['relevance']}")

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "rules_results.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    n = len(results)

    def share(cond):
        return sum(1 for x in results if cond(x)) / n

    summary = {
        "questions": n,
        "keyword_hit_at_1": share(lambda x: x["keyword_rank"] == 1),
        "keyword_hit_at_3": share(lambda x: x["keyword_rank"] != ""),
        "hybrid_hit_at_1": share(lambda x: x["hybrid_rank"] == 1),
        "hybrid_hit_at_3": share(lambda x: x["hybrid_rank"] != ""),
        "answer_cites_expected_paragraph": share(lambda x: x["cites_expected"]),
        "groundedness_avg": sum(float(x["groundedness"]) for x in results) / n,
        "groundedness_pass_rate": share(lambda x: float(x["groundedness"]) >= 3),
        "relevance_avg": sum(float(x["relevance"]) for x in results) / n,
        "relevance_pass_rate": share(lambda x: float(x["relevance"]) >= 3),
    }
    with open(os.path.join(OUT_DIR, "rules_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print()
    print(f"Retrieval  keyword: hit@1 {summary['keyword_hit_at_1']:.0%}  hit@3 {summary['keyword_hit_at_3']:.0%}"
          f"   hybrid: hit@1 {summary['hybrid_hit_at_1']:.0%}  hit@3 {summary['hybrid_hit_at_3']:.0%}")
    print(f"Answers    cite expected paragraph {summary['answer_cites_expected_paragraph']:.0%}"
          f"   groundedness avg {summary['groundedness_avg']:.1f}/5 (pass {summary['groundedness_pass_rate']:.0%})"
          f"   relevance avg {summary['relevance_avg']:.1f}/5 (pass {summary['relevance_pass_rate']:.0%})")


if __name__ == "__main__":
    main()

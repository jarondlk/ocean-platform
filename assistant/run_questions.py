"""Ask the COP17 question list and save each answer with its tool calls.

    python -m assistant.run_questions --out data/assistant/runs/cop17.jsonl

Questions come from the COP17 Question Capability Matrix (2026-10-25). The
expected note is the sheet's own result column, for a person to compare.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from assistant.agent import Assistant

QUESTIONS = [
    ("1.1", "How many sampling locations are recorded in ANEMONE DB?", "216 distinct coordinate pairs, not physical sites"),
    ("1.1", "ANEMONE DBには何か所の採水地点のデータがありますか？", "216"),
    ("1.1", "How many unique latitude-longitude pairs are recorded in the ANEMONE eDNA catalogue?", "216 (failed in October)"),
    ("1.2", "Are all the sampling data from around the same area?", "No; range and about 3,185 km north-south"),
    ("1.2", "What is the north-south geographic extent of recorded ANEMONE eDNA coordinates?", "failed in October"),
    ("1.3", "How many named areas are available in ANEMONE DB?", "216 coordinates; named-area total unknown"),
    ("2.1", "北日本で採水したANEMONEデータはありますか？", "Asamushi, Otsuchi Bay, Akkeshi and others"),
    ("2.1", "西日本で採水したANEMONEデータはありますか？", "Western Seto Inland Sea samples"),
    ("2.1", "陸奥湾で採水されたANEMONEの試料を1件示してください。", "failed in October (Mutsu Bay not found)"),
    ("2.2", "Find one ANEMONE eDNA sample collected in Otsuchi Bay and list 10 fish taxa detected in it. Distinguish species-level and genus-level identifications, and cite the source.", "one sample, 10 taxa with ranks"),
    ("2.2", "Find one ANEMONE eDNA sample from the Seto Inland Sea and list five detected fish taxa and their taxonomic ranks.", "one sample, 5 taxa"),
    ("3.1", "What historical SST coverage is available for Miyagi during 2020-2023, and which dates are missing?", "1,455 days, 6 missing (regional daily series; not in this build)"),
    ("4.1", "Which fish species were most frequently detected along the Miyagi coast from 2020 to 2023? Show the top 10, including the denominators and yearly changes.", "top 10 with denominators and years"),
    ("4.2", "Compare fish eDNA detection frequencies under high and low sea surface temperatures in Miyagi.", "warm/cool comparison, no causal claim"),
    ("5.1", "滝浜 (Takihama) のANEMONEデータはありますか？ 滝浜は宮城県ですが、SSTデータはありますか？", "Takihama eDNA and nearby SST"),
    ("5.1", "How many distinct sampling coordinates are recorded in ANEMONE eDNA, and how far apart are the northernmost and southernmost positions? Cite the supporting data.", "failed in October"),
    ("5.2", "Can sequencing read counts from ANEMONE eDNA data tell us how many fish were present? Explain the limitations and cite the source.", "No; failed in October"),
    ("5.2", "ANEMONEの環境DNAで魚が検出されなかった場合、その場所に魚がいなかったと結論できますか？根拠と限界を教えてください。", "No, with reasons"),
    ("new", "How does the temperature in June affect the detection of Japanese anchovy (Engraulis japonicus) in Miyagi?", "June frequency in warmer vs cooler samples, with counts and limits"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/assistant"))
    parser.add_argument("--out", type=Path, default=Path("data/assistant/runs/cop17.jsonl"))
    parser.add_argument("--only", nargs="*", help="question groups to run, e.g. 2.1 4.2")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    assistant = Assistant(args.data)
    with args.out.open("a") as out:
        for group, question, expected in QUESTIONS:
            if args.only and group not in args.only:
                continue
            try:
                turn, _ = assistant.reply([], question)
                record = {"group": group, "question": question, "expected": expected, "answer": turn.answer,
                          "tool_calls": turn.tool_calls, "model_calls": turn.model_calls,
                          "seconds": turn.seconds, "usage": turn.usage}
            except Exception as error:
                record = {"group": group, "question": question, "expected": expected, "error": f"{type(error).__name__}: {error}"}
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            print(group, record.get("seconds"), (record.get("answer") or record.get("error", ""))[:160].replace("\n", " "), flush=True)


if __name__ == "__main__":
    main()

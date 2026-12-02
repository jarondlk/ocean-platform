"""OCEAN system evaluation: retrieval (tool use) and answer quality, measured without expert review.

    .venv/bin/python -m evaluation.system.run --out evaluation/results/system_evaluation.json

questions.py builds the question set and computes each correct answer straight from the
data tables with its own pandas code (never through the assistant's tools). metrics.py
scores retrieval and answers deterministically; judge.py adds secondary model-judged
scores. run.py asks the real assistant every question and writes one results file that the
admin page shows.
"""

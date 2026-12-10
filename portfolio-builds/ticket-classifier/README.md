# Support ticket classifier: baseline, prompting and fine-tuning

This is a small reproducibility lab, not an accuracy claim on real support traffic. The four labels are **billing**, **access**, **delivery**, and **service**. Templates and scenario families are synthetic; **split by scenario family**, not by paraphrase. There are 192 train, 48 validation, and 48 test items, but the test has only four independent underlying families with repeated prefixes and paraphrases. Expand and independently annotate diverse, permissioned data before drawing production conclusions.

## No-download reproduction

Python 3.10+:

```sh
python dataset.py --out data
python -m unittest -v
python evaluate.py --data data --method baseline --split validation --output baseline-validation.json
python evaluate.py --data data --method baseline --split test --output baseline-test.json
```

Multinomial Naive Bayes learns word counts only from train and produces macro-F1, accuracy, class-level F1 and a confusion matrix. Baseline JSON files are retained. Use validation for development. Only run final experiments on test after freezing settings; if test results change your choices, create a new holdout.

## Optional: deterministic few-shot prompting

Use an OpenAI-compatible chat-completions endpoint you control. The prompt includes fixed definitions and one train example per class, with temperature zero. Invalid answers are counted, not silently replaced. Only send this project’s synthetic tickets unless there is separate approval to send real customer text. Set the client secret with `CLASSIFIER_API_KEY` if required.

```sh
python evaluate.py --data data --method prompt --split validation \
  --url http://127.0.0.1:8000/v1 --model YOUR_PINNED_MODEL --output prompt-validation.json
# Freeze the prompt and label definitions first, then run with --split test.
```

The pinned model and endpoint should be recorded. Temperature zero requests deterministic decoding but endpoint implementations can still vary.

## Optional: actual LoRA training on CPU

Create an isolated environment and install `requirements-lora.txt`. Download/cache the base model in an approved environment and pin its immutable Hugging Face revision. Training uses DistilBERT’s attention query/value projections, plus the sequence classification head; the script chooses the best checkpoint by validation macro-F1, saves the PEFT adapter and tokenizer, then reports held-out metrics.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-lora.txt
python train_lora.py --model distilbert/distilbert-base-uncased \
  --model-revision 12040accade4e8a0f71eabdb258fecc2e7e948be --data data --out lora-output
```

Keep the base-model revision, adapter artifact, data snapshot and all three reports when comparing. For reproducibility across machines, also record OS, Python and hardware. Optional MLflow is not configured. The checked-in [LoRA report](lora-test.json) records a real four-epoch CPU training run: 42 of 48 correct (87.5%), macro-F1 0.86667. The [Naive Bayes report](baseline-test.json) on the same synthetic holdout scored 66.7% and 0.67619. The base weights were cached locally at the pinned revision; the report uses the canonical model ID rather than that cache path. Model weights and adapters are not checked in. The prompt transport was tested against a local mock; no real chat model was scored.

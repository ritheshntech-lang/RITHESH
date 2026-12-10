"""Optional Hugging Face / PEFT adapter training; validation then held-out test."""
import argparse
import json
from pathlib import Path
from dataset import LABELS, load
from evaluate import metrics

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default="data")
    p.add_argument("--out", default="lora-output")
    p.add_argument("--model", default="distilbert-base-uncased")
    p.add_argument("--model-revision", required=True, help="Use an immutable model commit for reproducibility.")
    p.add_argument("--epochs", type=int, default=4)
    p.add_argument("--seed", type=int, default=41)
    args = p.parse_args()

    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding,
        Trainer, TrainingArguments, set_seed,
    )

    set_seed(args.seed)
    labels = {name: i for i, name in enumerate(LABELS)}
    inverse = dict(enumerate(LABELS))
    tokenizer = AutoTokenizer.from_pretrained(args.model, revision=args.model_revision)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.model, revision=args.model_revision, num_labels=len(LABELS), id2label=inverse, label2id=labels, use_safetensors=True)
    # The module names are for DistilBERT. For another architecture inspect target layers first.
    model = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_CLS, r=4, lora_alpha=8,
        lora_dropout=0.05, target_modules=["q_lin", "v_lin"],
        modules_to_save=["pre_classifier", "classifier"]))
    train, val, test = (load(args.data, split) for split in ("train", "validation", "test"))

    def tokenize(rows):
        items = Dataset.from_list([{"text": r["text"], "labels": labels[r["label"]]} for r in rows])
        return items.map(lambda batch: tokenizer(batch["text"], truncation=True, max_length=96),
                         batched=True, remove_columns=["text"])

    def compute(eval_pred):
        logits, target = eval_pred
        rows = [{"label": inverse[int(t)]} for t in target]
        report = metrics(rows, [inverse[int(i)] for i in logits.argmax(axis=-1)])
        return {k: report[k] for k in ("accuracy", "macro_f1")}

    output = Path(args.out)
    settings = TrainingArguments(output_dir=str(output / "checkpoints"), seed=args.seed, data_seed=args.seed,
        num_train_epochs=args.epochs, learning_rate=5e-4, per_device_train_batch_size=8,
        per_device_eval_batch_size=16, eval_strategy="epoch", save_strategy="epoch",
        load_best_model_at_end=True, metric_for_best_model="macro_f1", greater_is_better=True,
        report_to="none", use_cpu=True, full_determinism=True, save_total_limit=2,
        dataloader_num_workers=0)
    trainer = Trainer(model=model, args=settings, train_dataset=tokenize(train), eval_dataset=tokenize(val),
                      data_collator=DataCollatorWithPadding(tokenizer), compute_metrics=compute)
    trainer.train()
    trainer.save_model(str(output / "adapter"))
    tokenizer.save_pretrained(str(output / "adapter"))
    preds = trainer.predict(tokenize(test)).predictions.argmax(axis=-1)
    report = metrics(test, [inverse[int(i)] for i in preds])
    report.update(dataset="synthetic scenario-family split", split="test", method="lora",
                  model=args.model, model_revision=args.model_revision, seed=args.seed, epochs=args.epochs,
                  train_samples=len(train), validation_samples=len(val), validation_selected_metric="macro_f1")
    (output / "held-out.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()

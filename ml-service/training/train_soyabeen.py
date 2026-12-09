"""
Train the soybean seed-quality classifier (EfficientNet-B0) with a clean,
reproducible evaluation.

    python training/train_soyabeen.py                # from ml-service/
    python training/train_soyabeen.py --epochs 12

What it does
1. Finds every image under ../dataset/<class>/ and drops byte-identical
   duplicates, so the same picture cannot land in both train and test.
2. Makes a stratified 70/15/15 train/validation/test split with a fixed seed
   and saves it to training/splits/*.csv. Later runs reuse the saved split,
   so the test set never changes.
3. Fine-tunes an ImageNet-pretrained EfficientNet-B0 (last blocks + head).
   The best epoch is chosen on the validation set only.
4. Evaluates the chosen model once on the untouched test set and writes
   models/seed_model_metrics.json (accuracy, per-class scores, confusion matrix).

Preprocessing here must match app.py: resize to 224x224, ToTensor, ImageNet
normalisation.
"""

import argparse
import csv
import hashlib
import json
import os
import random
import time

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

HERE = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.dirname(HERE)

CLASS_NAMES = [
    "Broken soybeans",
    "Immature soybeans",
    "Intact soybeans",
    "Skin-damaged soybeans",
    "Spotted soybeans",
]
IMG_SIZE = 224
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]

EVAL_TRANSFORM = transforms.Compose([
    transforms.Resize((IMG_SIZE, IMG_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(MEAN, STD),
])
TRAIN_TRANSFORM = transforms.Compose([
    transforms.Resize((IMG_SIZE, IMG_SIZE)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomVerticalFlip(),
    transforms.RandomRotation(20),
    transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.15),
    transforms.ToTensor(),
    transforms.Normalize(MEAN, STD),
])


class SeedDataset(Dataset):
    def __init__(self, rows, data_dir, transform):
        self.rows, self.data_dir, self.transform = rows, data_dir, transform

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        rel, label = self.rows[i]
        img = Image.open(os.path.join(self.data_dir, rel)).convert("RGB")
        return self.transform(img), label


def list_images(data_dir):
    """All images as (relative_path, label), with byte-identical duplicates removed."""
    seen, rows, dropped = set(), [], 0
    for label, cls in enumerate(CLASS_NAMES):
        folder = os.path.join(data_dir, cls)
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                digest = hashlib.md5(f.read()).hexdigest()
            if digest in seen:
                dropped += 1
                continue
            seen.add(digest)
            rows.append((f"{cls}/{name}", label))
    return rows, dropped


def make_or_load_splits(data_dir, split_dir, seed):
    names = ("train", "val", "test")
    if all(os.path.exists(os.path.join(split_dir, f"{n}.csv")) for n in names):
        splits = {}
        for n in names:
            with open(os.path.join(split_dir, f"{n}.csv"), newline="", encoding="utf-8") as f:
                splits[n] = [(r["path"], int(r["label"])) for r in csv.DictReader(f)]
        print("Reusing saved split from", split_dir)
        return splits

    rows, dropped = list_images(data_dir)
    print(f"Found {len(rows)} unique images ({dropped} exact duplicates dropped)")
    labels = [r[1] for r in rows]
    train, rest = train_test_split(rows, test_size=0.30, stratify=labels, random_state=seed)
    val, test = train_test_split(rest, test_size=0.50, stratify=[r[1] for r in rest], random_state=seed)
    splits = {"train": train, "val": val, "test": test}

    os.makedirs(split_dir, exist_ok=True)
    for n, part in splits.items():
        with open(os.path.join(split_dir, f"{n}.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["path", "label"])
            w.writerows(sorted(part))
    print("Saved new split to", split_dir)
    return splits


def build_model():
    model = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.IMAGENET1K_V1)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, len(CLASS_NAMES))
    # Fine-tune only the last feature blocks and the head: fast on CPU and
    # enough for a 5-class task on top of ImageNet features.
    for p in model.features.parameters():
        p.requires_grad = False
    for block in model.features[6:]:
        for p in block.parameters():
            p.requires_grad = True
    return model


@torch.no_grad()
def predict(model, loader):
    model.eval()
    preds, labels = [], []
    for x, y in loader:
        preds.append(model(x).argmax(1))
        labels.append(y)
    return torch.cat(preds).numpy(), torch.cat(labels).numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ML_DIR, "..", "dataset"))
    ap.add_argument("--out", default=os.path.join(ML_DIR, "models", "best_seed_model.pth"))
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--patience", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    torch.set_num_threads(max(1, (os.cpu_count() or 2) - args.workers))

    splits = make_or_load_splits(os.path.abspath(args.data), os.path.join(HERE, "splits"), args.seed)
    for n, part in splits.items():
        counts = np.bincount([r[1] for r in part], minlength=len(CLASS_NAMES)).tolist()
        print(f"  {n:5s} {len(part):5d} images  per class {counts}")

    mk = lambda part, tf, shuffle: DataLoader(
        SeedDataset(part, args.data, tf), batch_size=args.batch_size, shuffle=shuffle,
        num_workers=args.workers, persistent_workers=args.workers > 0)
    train_loader = mk(splits["train"], TRAIN_TRANSFORM, True)
    val_loader = mk(splits["val"], EVAL_TRANSFORM, False)
    test_loader = mk(splits["test"], EVAL_TRANSFORM, False)

    model = build_model()
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=1e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.1)

    best_val, best_epoch, stale, history = -1.0, 0, 0, []
    for epoch in range(1, args.epochs + 1):
        t0 = time.time()
        model.train()
        correct = seen = 0
        loss_sum = 0.0
        for x, y in train_loader:
            optimizer.zero_grad()
            out = model(x)
            loss = criterion(out, y)
            loss.backward()
            optimizer.step()
            loss_sum += loss.item() * len(y)
            correct += (out.argmax(1) == y).sum().item()
            seen += len(y)
        scheduler.step()

        vp, vl = predict(model, val_loader)
        val_acc = float((vp == vl).mean())
        row = {"epoch": epoch, "train_loss": round(loss_sum / seen, 4),
               "train_acc": round(correct / seen, 4), "val_acc": round(val_acc, 4),
               "minutes": round((time.time() - t0) / 60, 1)}
        history.append(row)
        print(f"epoch {epoch:2d}  train_loss {row['train_loss']:.4f}  train_acc {row['train_acc']:.4f}  "
              f"val_acc {val_acc:.4f}  ({row['minutes']} min)", flush=True)

        if val_acc > best_val:
            best_val, best_epoch, stale = val_acc, epoch, 0
            torch.save(model.state_dict(), args.out)
            print(f"  saved best model -> {args.out}", flush=True)
        else:
            stale += 1
            if stale >= args.patience:
                print(f"  no improvement for {args.patience} epochs, stopping", flush=True)
                break

    # Evaluate the chosen model once on the held-out test set.
    model.load_state_dict(torch.load(args.out, map_location="cpu"))
    tp, tl = predict(model, test_loader)
    test_acc = float((tp == tl).mean())
    report = classification_report(tl, tp, target_names=CLASS_NAMES, output_dict=True, digits=4)
    cm = confusion_matrix(tl, tp).tolist()
    print("\nTEST SET (never used for training or model selection)")
    print(classification_report(tl, tp, target_names=CLASS_NAMES, digits=4))
    print("confusion matrix (rows = true, cols = predicted):")
    for name, r in zip(CLASS_NAMES, cm):
        print(f"  {name:24s} {r}")

    metrics = {
        "model": "EfficientNet-B0 (ImageNet-pretrained, fine-tuned features[6:] + head)",
        "split": {n: len(p) for n, p in splits.items()},
        "split_seed": args.seed,
        "best_epoch": best_epoch,
        "val_accuracy": round(best_val, 4),
        "test_accuracy": round(test_acc, 4),
        "test_macro_f1": round(report["macro avg"]["f1-score"], 4),
        "per_class": {c: {k: round(report[c][k], 4) for k in ("precision", "recall", "f1-score", "support")}
                      for c in CLASS_NAMES},
        "confusion_matrix": {"labels": CLASS_NAMES, "matrix": cm},
        "history": history,
    }
    out_json = os.path.join(os.path.dirname(args.out), "seed_model_metrics.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"\nTest accuracy {test_acc:.4f} | metrics written to {out_json}")


if __name__ == "__main__":
    main()

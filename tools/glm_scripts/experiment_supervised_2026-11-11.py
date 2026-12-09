#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""§2.5: supervised few-shot бейзлайн на корпусе 40 — TF-IDF + Rocchio / Naive Bayes, LOO.

Мотив (поиск 11.11): для маленького размеченного набора стандартный сильный бейзлайн —
TF-IDF + линейный/центроидный классификатор; честная оценка на 40 сегментах — leave-one-out
(модель не видит тестовый сегмент). Сравниваем с текущим rule-based (87,5 %) и меряем гибрид
«правила решают, модель — на воздержаниях».

Запуск: python -X utf8 experiment_supervised_2026-11-11.py
"""
from __future__ import annotations

import importlib
import json
import math
import pathlib
import re
import sys
from collections import Counter, defaultdict

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS))
sys.path.insert(0, str(HERE))
CORPUS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")
TOKEN = re.compile(r"[a-zа-яё0-9_.-]{2,}", re.I)
WORK = {"measurements", "issues", "upstream", "research", "reports", "scripts", "harness"}


def tokens(text: str) -> list[str]:
    ts = [t.lower() for t in TOKEN.findall(text)]
    return ts + [ts[i] + "_" + ts[i + 1] for i in range(len(ts) - 1)]


def build(corpus, by_id, text_of):
    docs, labels = [], []
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            continue
        docs.append(Counter(tokens(text_of(e))))
        labels.append(c.get("section"))
    return docs, labels


def tfidf(docs, train_idx):
    df = Counter()
    for i in train_idx:
        for t in docs[i]:
            df[t] += 1
    n = len(train_idx)
    idf = {t: math.log((1.0 + n) / (1.0 + d)) + 1.0 for t, d in df.items()}
    vecs = {}
    for i in train_idx:
        v = {t: (1.0 + math.log(c)) * idf.get(t, 1.0) for t, c in docs[i].items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs[i] = {t: x / norm for t, x in v.items()}
    return vecs, idf


def rocchio_predict(docs, labels, train_idx, test_i, idf):
    cent = defaultdict(Counter)
    cnt = Counter()
    for i in train_idx:
        v = {t: (1.0 + math.log(c)) * idf.get(t, 1.0) for t, c in docs[i].items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        for t, x in v.items():
            cent[labels[i]][t] += x / norm
        cnt[labels[i]] += 1
    q = {t: (1.0 + math.log(c)) * idf.get(t, 1.0) for t, c in docs[test_i].items()}
    qn = math.sqrt(sum(x * x for x in q.values())) or 1.0
    best, best_s = None, -1.0
    for lab, c in cent.items():
        cn = math.sqrt(sum(x * x for x in c.values())) or 1.0
        s = sum(q[t] * c[t] for t in q if t in c) / (qn * cn)
        if s > best_s:
            best, best_s = lab, s
    return best


def nb_predict(docs, labels, train_idx, test_i):
    cls = defaultdict(Counter)
    tot = Counter()
    voc = set()
    for i in train_idx:
        for t, c in docs[i].items():
            cls[labels[i]][t] += c
            tot[labels[i]] += c
            voc.add(t)
    v = len(voc) or 1
    prior = Counter(labels[i] for i in train_idx)
    n = len(train_idx)
    best, best_s = None, -1e9
    for lab in prior:
        s = math.log(prior[lab] / n)
        denom = tot[lab] + 1.0
        for t, c in docs[test_i].items():
            s += c * math.log((cls[lab].get(t, 0) + 1.0) / denom)
        if s > best_s:
            best, best_s = lab, s
    return best


def loo(docs, labels, predict):
    ok = 0
    misses = []
    for i in range(len(docs)):
        tr = [j for j in range(len(docs)) if j != i]
        vecs, idf = tfidf(docs, tr)
        if predict == "rocchio":
            pred = rocchio_predict(docs, labels, tr, i, idf)
        else:
            pred = nb_predict(docs, labels, tr, i)
        ok += 1 if pred == labels[i] else 0
        if pred != labels[i]:
            misses.append("%s:%s->%s" % (labels[i], pred, i))
    return ok / len(docs), misses


def main() -> int:
    ap = importlib.reload(importlib.import_module("inbox_autopilot"))
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    root = ap.Root(DOCS)
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    by_id = {}
    for e in entries:
        ap.classify(e, rules, secs, tpcs)
        by_id[e["id"]] = e
    rule_sec = {}
    rule_conf = {}
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e:
            rule_sec[c["id"]] = e["section"]
            rule_conf[c["id"]] = e.get("confidence", 0.0)
    texts = {
        "body": lambda e: ap.wide_text(e),
        "topic+outcome": lambda e: (ap.raw(e, "topic") or "") + "\n" + (ap.raw(e, "outcome") or ""),
        "topic+head": lambda e: (ap.raw(e, "topic") or "") + "\n" + (ap.raw(e, "head") or ""),
    }
    base = sum(1 for c in corpus if rule_sec.get(c["id"]) == c.get("section")) / len(corpus)
    print("правила: %.1f %%" % (100 * base))
    for name, tf in texts.items():
        docs, labels = build(corpus, by_id, tf)
        for model in ("rocchio", "nb"):
            acc, misses = loo(docs, labels, model)
            print("%-14s %-7s LOO %.1f %%  промахи: %s"
                  % (name, model, 100 * acc, " ".join(misses)))
        # гибрид: правила, а на воздержаниях/низкой уверенности — модель
        if name == "body":
            vecs, idf = tfidf(docs, list(range(len(docs))))
            hyb_ok = 0
            hyb_miss = []
            for i, c in enumerate(corpus):
                e = by_id.get(c.get("id"))
                if e is None:
                    continue
                cur = rule_sec.get(c["id"])
                if cur in WORK and rule_conf.get(c["id"], 0) >= 0.6:
                    pred = cur
                else:
                    pred = rocchio_predict(docs, labels, [j for j in range(len(docs)) if j != i],
                                           i, tfidf(docs, [j for j in range(len(docs)) if j != i])[1])
                hyb_ok += 1 if pred == c.get("section") else 0
                if pred != c.get("section"):
                    hyb_miss.append("%s:%s->%s" % ((c.get("id") or "")[:6], c.get("section"), pred))
            print("гибрид правила+Rocchio: %.1f %%  промахи: %s"
                  % (100 * hyb_ok / len(corpus), " ".join(hyb_miss)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Small supervised, content-only classifier for review suggestions.

Training happens in memory from the encrypted, consented reference. Feature
identifiers are keyed, not raw vocabulary. No serialized estimators or model
files are loaded or written. Scores order suggestions, never authorize filing.
"""

from collections import Counter, defaultdict, deque
import re
import warnings

VERSION = 2
MAX_DOCUMENTS = 1000
MAX_CLASSES = 80
MAX_TERMS_PER_DOCUMENT = 12000
TOKEN = re.compile(r"(?u)\b\w\w+\b")
SPACE = re.compile(r"\s\s+")


def features(text, ref):
    """Word 1–2 and within-word character 3–5 grams, keyed before storage."""
    text = text[:16000].lower()
    words = TOKEN.findall(text)
    terms = Counter("w:" + w for w in words)
    terms.update("w:" + a + " " + b for a, b in zip(words, words[1:]))
    for word in SPACE.sub(" ", text).split():
        padded = " " + word + " "
        for n in (3, 4, 5):
            terms.update("c:" + padded[i : i + n] for i in range(max(1, len(padded) - n + 1)))
            if len(padded) <= n:
                break
    # Bound unusually diverse documents. The raw terms leave scope here.
    return {
        term[0] + ref("supervised/v2:" + term)[:32]: count
        for term, count in terms.most_common(MAX_TERMS_PER_DOCUMENT)
    }


def fit(examples, ref, *, max_documents=MAX_DOCUMENTS):
    """Return a callable or None if insufficient data/runtime. Review-only.

    This production adaptation uses the same feature families and regularized
    balanced logistic regression as the development benchmark. Keying, caps,
    eligibility and fallback differ; independent validation is still required.
    """
    if type(max_documents) is not int or not 1 <= max_documents <= 2000:
        return None
    support = Counter(
        p["folder"]
        for p in examples
        if p.get("classifierVersion") == VERSION and p.get("classifierCounts")
    )
    rows = [
        p
        for p in examples
        if p.get("classifierVersion") == VERSION
        and p.get("classifierCounts")
        and support[p["folder"]] >= 2
    ]
    classes = {p["folder"] for p in rows}
    if len(classes) < 2 or len(classes) > MAX_CLASSES:
        return None
    if len(rows) > max_documents:
        # Prefer recent explicit confirmations, then balance across labels.
        # No classifier disappears just because the user confirmed another file.
        buckets = defaultdict(deque)
        for p in sorted(rows, key=lambda p: (-p.get("_reviewEvent", 0), p["digest"])):
            buckets[p["folder"]].append(p)
        rows = []
        active = sorted(buckets)
        while active and len(rows) < max_documents:
            for k in active:
                rows.append(buckets[k].popleft())
                if len(rows) == max_documents:
                    break
            active = [k for k in active if buckets[k]]
    try:
        import numpy as np
        from scipy.sparse import csr_matrix, hstack
        from sklearn.feature_extraction.text import TfidfTransformer
        from sklearn.linear_model import LogisticRegression
        from sklearn.exceptions import ConvergenceWarning
        from threadpoolctl import threadpool_limits

        def matrix(counts, vocabulary):
            data, indices, indptr = [], [], [0]
            for row in counts:
                for key, count in row.items():
                    if key in vocabulary:
                        indices.append(vocabulary[key])
                        data.append(count)
                indptr.append(len(data))
            return csr_matrix(
                (np.asarray(data, dtype=np.float64), indices, indptr),
                shape=(len(counts), len(vocabulary)),
            )

        counts = [p["classifierCounts"] for p in rows]
        # Fit separately normalized TF-IDF blocks, as in the benchmark.
        blocks = []
        for prefix, cap in (("w", 40000), ("c", 60000)):
            frequency, documents = Counter(), Counter()
            for row in counts:
                for k, v in row.items():
                    if k.startswith(prefix):
                        frequency[k] += v
                        documents[k] += 1
            vocab = {
                k: i
                for i, k in enumerate(
                    sorted(
                        (k for k in documents if documents[k] >= 2),
                        key=lambda k: (-frequency[k], k),
                    )[:cap]
                )
            }
            if not vocab:
                continue
            transformer = TfidfTransformer(sublinear_tf=True)
            transformed = transformer.fit_transform(matrix(counts, vocab))
            blocks.append((vocab, transformer, transformed))
        if not blocks:
            return None
        X = hstack([b[2] for b in blocks], format="csr")
        # Bound dense coefficient/training workspace on consumer hardware.
        if X.shape[1] * len(classes) > 5_000_000:
            return None
        clf = LogisticRegression(C=8, class_weight="balanced", max_iter=1000, random_state=715)
        with threadpool_limits(limits=1), warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            clf.fit(X, [p["folder"] for p in rows])
        del X
        transforms = [(v, t) for v, t, _ in blocks]

        def rank(text):
            try:
                raw = features(text, ref)
                combined = hstack(
                    [t.transform(matrix([raw], v)) for v, t in transforms], format="csr"
                )
                if not combined.nnz:
                    return []
                with threadpool_limits(limits=1):
                    p = clf.predict_proba(combined)[0]
                if not np.isfinite(p).all():
                    return []
                return [
                    (str(clf.classes_[int(i)]), float(p[i]))
                    for i in np.argsort(-p, kind="stable")[:3]
                ]
            except Exception:
                # No partial or unvalidated classifier output on failure.
                return []

        return rank, frozenset(classes)
    except Exception:
        # The lexical reference remains available if a dependency, optimizer
        # or fit fails. Do not log errors containing private feature data.
        return None

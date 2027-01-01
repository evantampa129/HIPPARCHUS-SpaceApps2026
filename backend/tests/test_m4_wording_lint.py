"""AUTHOR-TESTED, SYNTHETIC ONLY. Wording lint for the EXISTING Bayes baseline (hipparchus.bayes_baseline), new test only.

No change to the module, its priors, thresholds or labels (M4 remains EXPERIMENTAL). The lint states what the module must NOT
claim: M4 scores are log Bayes factors under stated priors, not calibrated probabilities, p-values, detections or significance.
"""

import re

import numpy as np
from hipparchus import bayes_baseline as bb
from hipparchus import m4_validation_fixtures as V

# We forbid words that would turn a sorting score into a scientific claim.
FORBIDDEN = re.compile(r"detect|significan|confiden|p[- ]?value|false[- ]alarm rate|certain|proven|discover", re.IGNORECASE)
NEGATION = re.compile(r"\b(not|no|never|without|neither|nor)\b", re.IGNORECASE)


# Yield every dict key and string value of a nested result for the wording scan.
def _strings(obj):
    """Yield every dict key and every string value of a nested result."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, str):
        yield obj


# One simulated result that the wording tests scan.
def _result():
    g = V.generate(V.TruthSpec(truth="H2", event_k=10.0), np.random.default_rng(3))
    n = len(g["d"])
    place = bb.PreparedPlace(g["a"], g["b"], g["d"], np.full(n, 1.0), np.full(n, 1.0), g["spec"].flux)
    res = bb.evaluate(place)
    return place, res


def test_labels_make_no_scientific_claim():
    for label in bb.LABELS.values():
        assert not FORBIDDEN.search(label), label


def test_evaluate_and_feature_row_strings_make_no_scientific_claim():
    place, res = _result()
    row = bb.feature_row(place, res)
    for s in list(_strings(res)) + list(_strings(row)):
        assert not FORBIDDEN.search(s), s


def test_docstring_probability_mentions_are_negated():
    # We accept the word "probability" only inside a sentence that also negates it.
    for obj in (bb, bb.evaluate, bb.rank_for_review, bb.feature_row):
        doc = obj.__doc__ or ""
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(doc.split())):
            if re.search(r"probabilit", sentence, re.IGNORECASE):
                assert NEGATION.search(sentence), sentence

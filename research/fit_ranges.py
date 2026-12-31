# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["scipy==1.15.3"]
# ///
"""Fit the frozen models on the October training tape alone. Replay does not require SciPy."""
import argparse
import json
import math

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import eye, hstack

from conditional import FEATURES, MODEL, QUANTILE, SIZES, WINDOW, pyth_base, training


def coefficients(cases):
    n = len(cases)
    x, y = np.array([c.x for c in cases]), np.array([c.btc for c in cases])
    fitted = {}
    for name, size in SIZES.items():
        # Minimise pinball loss. y = X beta + positive residual - negative residual.
        cost = np.r_[np.zeros(size), np.full(n, QUANTILE), np.full(n, 1 - QUANTILE)]
        solution = linprog(cost, A_eq=hstack([x[:, :size], eye(n), -eye(n)]), b_eq=y,
                           bounds=(0, None), method="highs")
        if not solution.success:
            raise RuntimeError(solution.message)
        fitted[name] = solution.x[:size].round(10).tolist()
    return fitted


def fit():
    cases = training()
    fitted = coefficients(cases)
    return {"training_sha256": pyth_base.SHA256, "matched": len(cases), "window": WINDOW,
            "quantile": QUANTILE, "features": list(FEATURES), "coefficients": fitted}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    model = fit()
    if args.check:
        frozen = json.loads(MODEL.read_text())
        for key, values in model.pop("coefficients").items():
            if not all(math.isclose(v, w, abs_tol=1e-7) for v, w in
                       zip(values, frozen["coefficients"][key], strict=True)):
                raise ValueError(f"Different fit for {key}")
        del frozen["coefficients"]
        if model != frozen:
            raise ValueError("Fit metadata changed")
        print("Reproduced the frozen range models.")
    else:
        MODEL.write_text(json.dumps(model, indent=2) + "\n")

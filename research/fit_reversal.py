# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["scipy==1.15.3"]
# ///
"""Train on the first 39 Pyth dates only. No exchange or test outcomes are loaded."""
import argparse
import json

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from fit_ranges import coefficients
from reversal import BASIC, EXTRA, MODEL, TRAIN_HASHES, inputs, logit, training


def logistic(x, y):
    mean, scale = x.mean(axis=0), x.std(axis=0)
    if np.any(scale == 0):
        raise ValueError("Constant predictor")
    design = np.column_stack([np.ones(len(y)), (x - mean) / scale])

    def objective(w):
        z = design @ w
        cost = np.logaddexp(0, z).sum() - y @ z + .5 * (w[1:] @ w[1:])
        grad = design.T @ (expit(z) - y)
        grad[1:] += w[1:]
        return cost, grad

    result = minimize(objective, np.zeros(design.shape[1]), jac=True,
                      method="BFGS", options={"gtol": 1e-6})
    if np.max(np.abs(result.jac)) > 1e-5 or not np.all(np.isfinite(result.x)):
        raise ArithmeticError(result.message)
    # Store coefficients back in the original feature units for an offline replay.
    slopes = result.x[1:] / scale
    return {"intercept": round(float(result.x[0] - mean @ slopes), 10),
            "slopes": slopes.round(10).tolist()}


def fit():
    eligible = list(training())
    labelled = [c for c in eligible if c.result is not None]
    y = np.array([c.result == 1 for c in labelled], dtype=float)
    print(f"Training on {len(labelled)} of {len(eligible)} transactions, {int(y.sum())} reversals.")
    ranges = {"fixed": [10.0], **coefficients(labelled)}
    models = {}
    for name in (*ranges, "direct", "history"):
        coeff = ranges.get(name)
        size = len(BASIC) if name == "direct" else len(BASIC + EXTRA)
        x = np.array([inputs(c, coeff)[:size] for c in labelled])
        model = {"radius": coeff, **logistic(x, y)}
        if coeff and model["slopes"][0] <= 0:
            raise ArithmeticError("Range calibration inverted the ranking")
        ordered = sorted(logit(c, model) for c in eligible)
        model["cutoff"] = ordered[len(ordered) // 20 - 1]
        models[name] = model
    return {"training_sha256": TRAIN_HASHES, "features": list(BASIC + EXTRA),
            "eligible": len(eligible), "matched": len(labelled), "prevalence": float(y.mean()),
            "models": models}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    fit_data = fit()
    if args.check:
        saved = json.loads(MODEL.read_text())
        old = saved.pop("models")
        current = fit_data.pop("models")
        if saved != fit_data or old.keys() != current.keys():
            raise ValueError("Fit metadata changed")
        for name in old:
            for key, value in old[name].items():
                if value is not None:
                    np.testing.assert_allclose(value, current[name][key], atol=1e-6, rtol=1e-6)
        print("Verified reversal fit.")
    else:
        MODEL.write_text(json.dumps(fit_data, indent=2) + "\n")

"""
Portfolio Risk, Correlation Clustering & Value-at-Risk (VaR) Analyzer.

Computes diversification score, Herfindahl-Hirschman concentration index (HHI),
portfolio annualized volatility, 95% 1-month Value-at-Risk (VaR), Sharpe proxy,
and asset correlation clusters across holdings using Agglomerative Clustering.
Uses domain asset-class return/covariance priors when live market tick series are absent.
"""
import math
from typing import Any

import numpy as np
from sklearn.cluster import AgglomerativeClustering


# Annualized mean return, volatility, and latent factor loadings (equity, rate, inflation)
_ASSET_PRIORS: dict[str, dict[str, Any]] = {
    "STOCKS":       {"ret": 0.135, "vol": 0.21, "factors": (0.95, -0.15, 0.10)},
    "EQUITY":       {"ret": 0.135, "vol": 0.21, "factors": (0.95, -0.15, 0.10)},
    "MUTUAL_FUNDS": {"ret": 0.120, "vol": 0.16, "factors": (0.85, -0.10, 0.10)},
    "ETF":          {"ret": 0.115, "vol": 0.15, "factors": (0.88, -0.12, 0.08)},
    "CRYPTO":       {"ret": 0.180, "vol": 0.58, "factors": (0.45, -0.05, 0.20)},
    "GOLD":         {"ret": 0.085, "vol": 0.13, "factors": (-0.15, 0.20, 0.90)},
    "BONDS":        {"ret": 0.075, "vol": 0.06, "factors": (-0.10, 0.90, 0.15)},
    "FD":           {"ret": 0.068, "vol": 0.015, "factors": (0.00, 0.85, 0.05)},
    "PPF":          {"ret": 0.071, "vol": 0.01, "factors": (0.00, 0.85, 0.05)},
    "REAL_ESTATE":  {"ret": 0.095, "vol": 0.12, "factors": (0.25, 0.15, 0.65)},
    "OTHER":        {"ret": 0.080, "vol": 0.12, "factors": (0.35, 0.30, 0.20)},
}


def analyze_portfolio_risk(holdings: list[dict[str, Any]], risk_free_rate: float = 0.065) -> dict[str, Any]:
    """Compute portfolio covariance, 95% monthly VaR, diversification score, and correlation clusters."""
    valid = []
    for h in holdings:
        qty = float(h.get("quantity") or 0.0)
        price = float(h.get("current_price") or h.get("purchase_price") or 0.0)
        val = qty * price
        if val > 0:
            valid.append({
                "name": str(h.get("name") or "Holding"),
                "asset_type": str(h.get("asset_type") or "OTHER").upper(),
                "value": val,
            })

    if not valid:
        return {
            "model_version": "hrp-cluster-var-v1",
            "has_holdings": False,
            "total_value": 0.0,
            "annualized_volatility_pct": 0.0,
            "expected_annual_return_pct": 0.0,
            "sharpe_proxy": 0.0,
            "monthly_var_95_inr": 0.0,
            "diversification_score": 0,
            "concentration_hhi": 1.0,
            "clusters": [],
            "alerts": ["Add investment holdings to evaluate correlation clusters and downside VaR."],
            "methodology_note": "Asset-class prior covariance + Agglomerative Clustering (synthetic return priors when live ticks absent).",
        }

    total_val = sum(v["value"] for v in valid)
    weights = np.array([v["value"] / total_val for v in valid], dtype=float)
    n = len(valid)

    vols = np.array([_ASSET_PRIORS.get(v["asset_type"], _ASSET_PRIORS["OTHER"])["vol"] for v in valid], dtype=float)
    rets = np.array([_ASSET_PRIORS.get(v["asset_type"], _ASSET_PRIORS["OTHER"])["ret"] for v in valid], dtype=float)
    factors = np.array([_ASSET_PRIORS.get(v["asset_type"], _ASSET_PRIORS["OTHER"])["factors"] for v in valid], dtype=float)

    # Normalize factor vectors to construct a positive-semidefinite correlation matrix
    norms = np.linalg.norm(factors, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    f_unit = factors / norms
    corr = f_unit @ f_unit.T
    # Give idiosyncratic variation between distinct holdings of same asset class
    corr = 0.85 * corr + 0.15 * np.eye(n)
    np.fill_diagonal(corr, 1.0)
    cov = np.outer(vols, vols) * corr

    port_var = float(weights.T @ cov @ weights)
    port_vol = math.sqrt(max(0.0, port_var))
    port_ret = float(weights.T @ rets)
    sharpe = round((port_ret - risk_free_rate) / max(port_vol, 1e-4), 2)

    monthly_vol = port_vol / math.sqrt(12.0)
    monthly_var_95 = round(total_val * max(0.0, 1.645 * monthly_vol - (port_ret / 12.0)), 2)

    hhi = float(np.sum(weights ** 2))
    # Weighted-volatility diversification ratio
    undiversified_vol = float(weights.T @ vols)
    div_ratio = undiversified_vol / max(port_vol, 1e-4)
    div_score = int(max(10, min(100, round(45.0 * (1.0 - hhi) + 35.0 * min(div_ratio - 1.0, 1.0) + 20.0))))

    # Correlation clustering into risk buckets
    clusters_out: list[dict[str, Any]] = []
    if n == 1:
        clusters_out.append({
            "cluster_id": 0,
            "share_pct": 100.0,
            "holdings": [valid[0]["name"]],
            "dominant_asset_type": valid[0]["asset_type"],
        })
    else:
        dist = np.sqrt(np.clip(0.5 * (1.0 - corr), 0.0, 1.0))
        k = min(3, n)
        labels = AgglomerativeClustering(n_clusters=k, metric="precomputed", linkage="average").fit_predict(dist)
        for cid in range(k):
            idxs = [i for i, lbl in enumerate(labels) if lbl == cid]
            if not idxs:
                continue
            share = round(float(sum(weights[i] for i in idxs) * 100.0), 1)
            dom_type = valid[max(idxs, key=lambda i: weights[i])]["asset_type"]
            clusters_out.append({
                "cluster_id": int(cid),
                "share_pct": share,
                "holdings": [valid[i]["name"] for i in idxs],
                "dominant_asset_type": dom_type,
            })
        clusters_out.sort(key=lambda c: c["share_pct"], reverse=True)

    alerts: list[str] = []
    if clusters_out and clusters_out[0]["share_pct"] >= 75.0:
        alerts.append(
            f"High correlation concentration: {clusters_out[0]['share_pct']}% sits in one correlated cluster ({clusters_out[0]['dominant_asset_type']})."
        )
    if port_vol >= 0.22:
        alerts.append(f"Elevated portfolio volatility ({port_vol * 100:.1f}% annualized); adding Debt/Gold dampens drawdowns.")
    if not alerts:
        alerts.append("Portfolio risk and cross-asset diversification look balanced across correlation clusters.")

    return {
        "model_version": "hrp-cluster-var-v1",
        "has_holdings": True,
        "total_value": round(total_val, 2),
        "annualized_volatility_pct": round(port_vol * 100.0, 2),
        "expected_annual_return_pct": round(port_ret * 100.0, 2),
        "sharpe_proxy": sharpe,
        "monthly_var_95_inr": monthly_var_95,
        "diversification_score": div_score,
        "concentration_hhi": round(hhi, 3),
        "clusters": clusters_out,
        "alerts": alerts,
        "methodology_note": "Asset-class factor covariance + Agglomerative Clustering (prior volatility assumptions; not live exchange tick history).",
    }

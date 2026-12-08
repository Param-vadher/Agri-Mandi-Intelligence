"""Inter-mandi arbitrage calculator and NumPy vectorized profit matrix generator."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from app.core.exceptions import DataValidationError


class ArbitrageCalculator:
    """Compute academic net arbitrage margin and NumPy pairwise profit matrices."""

    def __init__(self, opportunity_threshold_pct: float = 12.0) -> None:
        self.opportunity_threshold_pct = float(opportunity_threshold_pct)

    def classify_margin(self, net_margin_pct: float) -> Dict[str, str]:
        """Classify margin against academic opportunity threshold (> 12%)."""
        if net_margin_pct > self.opportunity_threshold_pct:
            return {
                "code": "above_threshold",
                "label": f"Above academic opportunity threshold (>{self.opportunity_threshold_pct:.0f}%)",
                "badge": "success",
            }
        if net_margin_pct > 0:
            return {
                "code": "positive_below_threshold",
                "label": f"Positive margin below threshold (0% - {self.opportunity_threshold_pct:.0f}%)",
                "badge": "info",
            }
        if abs(net_margin_pct) < 1e-9:
            return {
                "code": "break_even",
                "label": "Break-even (0%)",
                "badge": "warning",
            }
        return {
            "code": "negative",
            "label": "Negative estimated margin (<0%)",
            "badge": "danger",
        }

    def calculate_single(
        self,
        source_modal_price: float,
        destination_modal_price: float,
        freight_per_quintal: float,
        quantity_quintals: float = 1.0,
        additional_cost_per_quintal: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Compute exact academic arbitrage formula alongside optional enhanced cost-adjusted estimate.

        Academic formula:
        Net Arbitrage Margin (%) = ((Destination Modal Price - Source Modal Price - Freight per Quintal) / Source Modal Price) * 100
        """
        if source_modal_price <= 0:
            raise DataValidationError("Source modal price must be greater than zero.")
        if destination_modal_price <= 0:
            raise DataValidationError("Destination modal price must be greater than zero.")
        if freight_per_quintal < 0:
            raise DataValidationError("Freight per quintal cannot be negative.")
        if quantity_quintals <= 0:
            raise DataValidationError("Quantity must be greater than zero.")

        gross_spread = round(destination_modal_price - source_modal_price, 2)
        total_freight = round(freight_per_quintal * quantity_quintals, 2)
        net_advantage_per_qtl = round(destination_modal_price - source_modal_price - freight_per_quintal, 2)
        total_net_advantage = round(net_advantage_per_qtl * quantity_quintals, 2)
        net_margin_pct = round((net_advantage_per_qtl / source_modal_price) * 100.0, 2)
        break_even_dest_price = round(source_modal_price + freight_per_quintal, 2)
        classification = self.classify_margin(net_margin_pct)

        # Enhanced estimate (including handling, packaging, storage, commissions, spoilage)
        enhanced_net_per_qtl = round(net_advantage_per_qtl - additional_cost_per_quintal, 2)
        enhanced_total_net = round(enhanced_net_per_qtl * quantity_quintals, 2)
        enhanced_margin_pct = round((enhanced_net_per_qtl / source_modal_price) * 100.0, 2)
        enhanced_break_even_dest = round(source_modal_price + freight_per_quintal + additional_cost_per_quintal, 2)

        return {
            "source_modal_price": round(source_modal_price, 2),
            "destination_modal_price": round(destination_modal_price, 2),
            "gross_price_spread": gross_spread,
            "freight_per_quintal": round(freight_per_quintal, 2),
            "quantity_quintals": round(quantity_quintals, 2),
            "total_freight": total_freight,
            "net_advantage_per_quintal": net_advantage_per_qtl,
            "total_estimated_net_advantage": total_net_advantage,
            "net_margin_pct": net_margin_pct,
            "break_even_destination_price": break_even_dest_price,
            "classification": classification,
            "enhanced_estimate": {
                "additional_cost_per_quintal": round(additional_cost_per_quintal, 2),
                "net_advantage_per_quintal": enhanced_net_per_qtl,
                "total_estimated_net_advantage": enhanced_total_net,
                "net_margin_pct": enhanced_margin_pct,
                "break_even_destination_price": enhanced_break_even_dest,
                "classification": self.classify_margin(enhanced_margin_pct),
            },
            "disclaimer": "Estimated analytical comparison based on reported modal prices and freight assumptions; not a guaranteed profit.",
        }

    def compute_profit_matrix(
        self,
        market_names: List[str],
        prices: np.ndarray,
        freight_matrix: np.ndarray,
        top_n: int = 25,
    ) -> Dict[str, Any]:
        """
        Use NumPy broadcasting to compute pairwise inter-mandi arbitrage matrices:
        Net Advantage(i, j) = Destination Price(j) - Source Price(i) - Freight(i, j).
        Diagonal and missing price/freight pairs remain NaN (converted to None in JSON).
        """
        n = len(market_names)
        if n == 0:
            return {
                "markets": [],
                "net_advantage_matrix": [],
                "net_margin_pct_matrix": [],
                "freight_matrix": [],
                "opportunities": [],
                "summary": {"total_pairs": 0, "positive_pairs": 0, "above_threshold_pairs": 0},
            }

        p = np.asarray(prices, dtype=np.float64)
        f = np.asarray(freight_matrix, dtype=np.float64)
        if p.shape != (n,) or f.shape != (n, n):
            raise DataValidationError("Price vector and freight matrix dimensions must match market count.")

        # Broadcasting: dest_prices[1, n] - source_prices[n, 1] - freight[n, n]
        source_col = p[:, np.newaxis]
        dest_row = p[np.newaxis, :]
        net_adv = dest_row - source_col - f

        # Safe division keeping missing/zero source prices as NaN
        with np.errstate(divide="ignore", invalid="ignore"):
            net_margin_pct = np.where(source_col > 0, (net_adv / source_col) * 100.0, np.nan)

        # Diagonal is same-market -> Not Applicable (NaN)
        diag_idx = np.arange(n)
        net_adv[diag_idx, diag_idx] = np.nan
        net_margin_pct[diag_idx, diag_idx] = np.nan
        f_clean = f.copy()
        f_clean[diag_idx, diag_idx] = np.nan

        valid_mask = ~np.isnan(net_margin_pct)
        positive_count = int(np.sum(valid_mask & (net_margin_pct > 0)))
        above_thresh_count = int(np.sum(valid_mask & (net_margin_pct > self.opportunity_threshold_pct)))

        # Build ranked opportunity table from valid pairs
        opportunities: List[Dict[str, Any]] = []
        valid_indices = np.argwhere(valid_mask)
        for i, j in valid_indices:
            adv_val = float(net_adv[i, j])
            pct_val = float(net_margin_pct[i, j])
            opportunities.append(
                {
                    "source_mandi": market_names[i],
                    "destination_mandi": market_names[j],
                    "source_price": round(float(p[i]), 2),
                    "destination_price": round(float(p[j]), 2),
                    "freight_per_quintal": round(float(f_clean[i, j]), 2),
                    "net_advantage_per_quintal": round(adv_val, 2),
                    "net_margin_pct": round(pct_val, 2),
                    "classification": self.classify_margin(pct_val),
                }
            )

        opportunities.sort(key=lambda x: x["net_margin_pct"], reverse=True)

        def _matrix_to_list(mat: np.ndarray) -> List[List[Optional[float]]]:
            out: List[List[Optional[float]]] = []
            for row in mat:
                out.append([None if np.isnan(val) else round(float(val), 2) for val in row])
            return out

        return {
            "markets": market_names,
            "net_advantage_matrix": _matrix_to_list(net_adv),
            "net_margin_pct_matrix": _matrix_to_list(net_margin_pct),
            "freight_matrix": _matrix_to_list(f_clean),
            "opportunities": opportunities[:top_n],
            "summary": {
                "total_valid_pairs": int(np.sum(valid_mask)),
                "positive_pairs": positive_count,
                "above_threshold_pairs": above_thresh_count,
                "threshold_pct": self.opportunity_threshold_pct,
            },
        }

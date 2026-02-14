"""
Cálculo de haber inicial de jubilación (régimen general Ley 24.241)
para beneficios iniciados ANTES del 1/12/2025.

Componentes:
- PBU: Prestación Básica Universal
- PC:  Prestación Compensatoria (aportes hasta 30/06/1994)
- PAP: Prestación Adicional por Permanencia (aportes desde 01/07/1994)

Metodología:
1) Se actualizan las remuneraciones de los últimos 120 meses con RIPTE.
2) Se calcula el promedio de esas 120 remuneraciones actualizadas (RAP).
3) Con ese promedio se calculan PC y PAP.
4) Se suma PBU + PC + PAP.

Este script NO descarga datos oficiales ni fija montos de PBU:
- Debes aportar:
    * años de servicio antes y después de 07/1994
    * monto de PBU vigente al momento de la jubilación
    * salarios mensuales y la serie RIPTE en CSV/Excel
"""

from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import Tuple
import pandas as pd

# --------------------------------------------------------------------
# Data models
# --------------------------------------------------------------------

@dataclass
class RetirementParams:
    """
    Calculation parameters for the individual.
    """
    retirement_date: date          # Example: date(2025, 8, 19)
    years_pre_94: float            # Years of service before 30/06/1994
    years_post_94: float           # Years of service after 01/07/1994
    pbu_base_amount: float         # Base PBU amount (no increment yet)
    minimum_benefit: float | None = None   # Legal floor (optional)
    # TODO: maximum_benefit: float | None = None   # Legal ceiling (optional)

# --------------------------------------------------------------------
# Date helpers
# --------------------------------------------------------------------

def period_to_date(period: str) -> date:
    """
    Convert 'YYYY-MM' to a date (first day of month).
    """
    year, month = map(int, period.split("-"))
    return date(year, month, 1)


# --------------------------------------------------------------------
# Load salary and RIPTE data
# --------------------------------------------------------------------

def load_salaries(path: str) -> pd.DataFrame:
    """
    Load salary data.
    Required columns:
        period  -> 'YYYY-MM'
        salary  -> taxable gross salary (no SAC)
    """
    if path.lower().endswith((".xls", ".xlsx")):
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)

    df = df.copy()
    df["period"] = df["period"].astype(str)
    df["date"] = df["period"].apply(period_to_date)
    df["salary"] = df["salary"].astype(float)
    return df.sort_values("date")


def load_ripte(path: str) -> pd.DataFrame:
    """
    Load RIPTE index series.
    Required columns:
        period  -> 'YYYY-MM'
        index   -> RIPTE index (any consistent scale)
    """
    if path.lower().endswith((".xls", ".xlsx")):
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)

    df = df.copy()
    df["period"] = df["period"].astype(str)
    df["date"] = df["period"].apply(period_to_date)
    df["index"] = df["index"].astype(float)
    return df.sort_values("date")


# --------------------------------------------------------------------
# Update salaries using RIPTE
# --------------------------------------------------------------------

def update_salaries_with_ripte(
    salaries: pd.DataFrame,
    ripte: pd.DataFrame,
    base_period: str,
) -> pd.DataFrame:
    """
    Update salaries to a chosen base period using RIPTE.

    Formula:
        updated_salary = salary * (ripte_base / ripte_month)

    Comentario:
    - ANSES usa RIPTE para actualizar salarios históricos al valor base.
    """
    base_row = ripte.loc[ripte["period"] == base_period]
    if base_row.empty:
        raise ValueError(f"No RIPTE found for base period '{base_period}'")

    ripte_base = float(base_row["index"].iloc[0])

    merged = salaries.merge(
        ripte[["period", "index"]],
        on="period",
        how="left",
        validate="many_to_one"
    )

    if merged["index"].isna().any():
        missing = merged.loc[merged["index"].isna(), "period"].unique()
        raise ValueError(f"Missing RIPTE values for periods: {', '.join(missing)}")

    merged["update_coef"] = ripte_base / merged["index"]
    merged["salary_updated"] = merged["salary"] * merged["update_coef"]

    return merged


# --------------------------------------------------------------------
# Compute average of updated salaries (120-month RAP)
# --------------------------------------------------------------------

def compute_120_month_average(
    updated_salaries: pd.DataFrame,
    retirement_date: date,
) -> Tuple[float, pd.DataFrame]:
    """
    Select last 120 months BEFORE the retirement month and compute average.

    Comentario:
    - La ley exige usar los últimos 120 salarios actualizados.
    """
    cutoff = date(retirement_date.year, retirement_date.month, 1)

    df = updated_salaries[updated_salaries["date"] < cutoff].copy()
    df = df.sort_values("date").tail(120)

    if len(df) < 120:
        raise ValueError(
            f"Only {len(df)} salary months found. Need 120 for standard ANSES calculation."
        )

    avg_salary = df["salary_updated"].mean()
    return float(avg_salary), df


# --------------------------------------------------------------------
# Compute PBU, PC, PAP
# --------------------------------------------------------------------

def compute_pbu(params: RetirementParams) -> float:
    """
    PBU = pbu_base * (1 + 1% per service year above 30, up to +15 years)

    Comentario:
    - Se aplica 1% extra por cada año de servicio superior a 30.
    """
    total_years = params.years_pre_94 + params.years_post_94
    extra_years = max(0.0, min(total_years - 30.0, 15.0))
    return params.pbu_base_amount * (1.0 + 0.01 * extra_years)


def compute_pc(avg_salary: float, years_pre_94: float) -> float:
    """
    PC = 1.5% * years_pre_94 * avg_salary
    """
    return avg_salary * (0.015 * years_pre_94)


def compute_pap(avg_salary: float, years_post_94: float) -> float:
    """
    PAP = 1.5% * years_post_94 * avg_salary
    """
    return avg_salary * (0.015 * years_post_94)


# --------------------------------------------------------------------
# Compute final retirement benefit
# --------------------------------------------------------------------

def compute_retirement_benefit(
    params: RetirementParams,
    salaries_path: str,
    ripte_path: str,
    ripte_base_period: str,
) -> dict:
    """
    Compute the final initial retirement benefit (PBU + PC + PAP).

    Comentario:
    - Salaries and RIPTE must be pre-cleaned and standardized.
    """
    salaries = load_salaries(salaries_path)
    ripte = load_ripte(ripte_path)

    updated = update_salaries_with_ripte(
        salaries=salaries,
        ripte=ripte,
        base_period=ripte_base_period
    )

    avg120, last120_df = compute_120_month_average(
        updated,
        retirement_date=params.retirement_date
    )

    pbu = compute_pbu(params)
    pc = compute_pc(avg120, params.years_pre_94)
    pap = compute_pap(avg120, params.years_post_94)

    total = pbu + pc + pap

    # Apply legal minimum if provided
    if params.minimum_benefit is not None:
        total = max(total, params.minimum_benefit)

    # TODO: Apply legal maximum if provided

    return {
        "retirement_date": params.retirement_date.isoformat(),
        "avg_salary_120_updated": round(avg120, 2),
        "pbu": round(pbu, 2),
        "pc": round(pc, 2),
        "pap": round(pap, 2),
        "total_initial_benefit": round(total, 2),
        "last_120_dataframe": last120_df,  # useful for debugging
    }


# --------------------------------------------------------------------
# Example run
# --------------------------------------------------------------------

if __name__ == "__main__":

    params = RetirementParams(
        retirement_date=date(2025, 8, 19), # 19/08/2025
        years_pre_94=15.25,                # 1993-1980+1 + 9/12 + 6/12
        years_post_94=31.166666667,        # 2024-1995+1 +6/12 +8/12
        pbu_base_amount=143_780.36,        # PBU official value from Aug-2025
        minimum_benefit=None,
    )

    result = compute_retirement_benefit(
        params=params,
        salaries_path="salaries_gabriel.csv",
        ripte_path="ripte_sep25.csv",
        ripte_base_period="2025-09",
    )

    print("=== ANSES Retirement Benefit Calculation ===")
    print(f"Retirement date        : {result['retirement_date']}")
    print(f"Updated 120-month avg  : {result['avg_salary_120_updated']}")
    print(f"PBU                    : {result['pbu']}")
    print(f"PC                     : {result['pc']}")
    print(f"PAP                    : {result['pap']}")
    print(f"Total Initial Benefit  : {result['total_initial_benefit']}")

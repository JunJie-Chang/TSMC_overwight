"""
Capital Crowding Effect (資金排擠效應) Validation
Test how TSMC (2330.TW) extreme price movements affect liquidity/returns
of small/mid-cap stocks (OTC index ^TWO) in the Taiwan stock market.

Note: Yahoo Finance often has no history for ^TWO. The script will then use
006201.TWO (元大富櫃50 ETF) as an OTC proxy; results are comparable but not
identical to the official OTC index.
"""

import os
import yfinance as yf
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ============== Parameters ==============
START_DATE = "2020-01-01"
END_DATE = datetime.now().strftime("%Y-%m-%d")
NORMAL_LOW = -0.02   # -2%
NORMAL_HIGH = 0.02   # +2%
SURGE_THRESHOLD = 0.025  # +2.5% for TSMC Surge Day (parameterized)


TICKERS = ["2330.TW", "^TWII", "^TWO"]
# Fallback for OTC when ^TWO has no data on Yahoo: 006201.TWO = 元大富櫃50 ETF
OTC_FALLBACK_TICKER = "006201.TWO"
MIN_VALID_ROWS = 100  # 至少需要約 100 個交易日才視為下載成功
MAX_NAN_RATIO = 0.5   # 任一模組欄位缺失比例不得超過 50%


def validate_downloaded_data(adj_close, tsmc_col, twii_col, otc_col, min_rows=None, max_nan_ratio=None):
    """
    防呆：確認 yfinance 下載的資料可用。
    檢查筆數、日期範圍、必要欄位與缺失比例，不合格則 SystemExit。
    """
    min_rows = min_rows or MIN_VALID_ROWS
    max_nan_ratio = max_nan_ratio or MAX_NAN_RATIO
    cols = [tsmc_col, twii_col, otc_col]

    if adj_close.empty:
        raise SystemExit("[防呆] 下載結果為空，請檢查標的與日期區間。")
    for c in cols:
        if c not in adj_close.columns:
            raise SystemExit(f"[防呆] 缺少必要欄位: {c}。目前欄位: {list(adj_close.columns)}")

    n = len(adj_close)
    if n < min_rows:
        raise SystemExit(
            f"[防呆] 有效筆數不足: 僅 {n} 筆（至少需 {min_rows} 筆）。"
            "請確認日期區間或標的是否有資料。"
        )

    for c in cols:
        nan_ratio = adj_close[c].isna().mean()
        if nan_ratio > max_nan_ratio:
            raise SystemExit(
                f"[防呆] 欄位 {c} 缺失過多: {nan_ratio*100:.1f}% 為 NaN（上限 {max_nan_ratio*100:.0f}%）。"
            )

    start = adj_close.index.min().strftime("%Y-%m-%d")
    end = adj_close.index.max().strftime("%Y-%m-%d")
    print("\n[資料驗證] 下載成功，可進行後續分析：")
    print(f"  日期區間: {start} ~ {end}")
    print(f"  有效交易日數: {n}")
    print(f"  使用欄位: TSMC={tsmc_col}, TWII={twii_col}, OTC={otc_col}\n")


def fetch_data():
    """Download daily historical data for TSMC, TWII, OTC (^TWO)."""
    print("Fetching data from Yahoo Finance...")
    data = yf.download(
        TICKERS,
        start=START_DATE,
        end=END_DATE,
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )
    return data


def extract_adj_close_and_volume(raw):
    """
    Extract Adj Close and Volume. yfinance with group_by='ticker' returns
    MultiIndex columns: (Adj Close, 2330.TW), (Volume, 2330.TW), ...
    """
    if raw.empty:
        return None, None

    if isinstance(raw.columns, pd.MultiIndex):
        # group_by="ticker": level 0 = metric, level 1 = ticker
        if "Adj Close" in raw.columns.get_level_values(0):
            adj_close = raw["Adj Close"].copy()
            # Standardize column names (yfinance may return tuple or str)
            adj_close.columns = [c if isinstance(c, str) else c for c in adj_close.columns]
        else:
            adj_close = pd.DataFrame()
        if "Volume" in raw.columns.get_level_values(0):
            volume_df = raw["Volume"].copy()
            volume_df.columns = [c if isinstance(c, str) else c for c in volume_df.columns]
        else:
            volume_df = pd.DataFrame()
    else:
        # Single ticker or flattened columns
        adj_close = pd.DataFrame(index=raw.index)
        volume_df = pd.DataFrame(index=raw.index)
        for t in TICKERS:
            for col in raw.columns:
                c = str(col)
                if (t in c or t.replace("^", "") in c) and "Adj" in c:
                    adj_close[t] = raw[col]
                if (t in c or t.replace("^", "") in c) and "Vol" in c:
                    volume_df[t] = raw[col]

    return adj_close, volume_df


def main():
    # ---------- 1. Data Fetching ----------
    raw = fetch_data()
    if raw.empty:
        raise SystemExit("No data downloaded. Check tickers and date range.")

    adj_close, volume_df = extract_adj_close_and_volume(raw)

    # Fallback: download each ticker separately and align (handles ^TWO missing on Yahoo)
    if adj_close is None or adj_close.shape[1] < 3:
        adj_close = pd.DataFrame(index=pd.DatetimeIndex([]))
        volume_df = pd.DataFrame(index=pd.DatetimeIndex([]))
        for t in TICKERS:
            tmp = yf.download(t, start=START_DATE, end=END_DATE, progress=False, auto_adjust=False)
            if not tmp.empty and not (isinstance(tmp.columns, pd.MultiIndex) and tmp["Adj Close"].isna().all().all()):
                ac = tmp["Adj Close"] if isinstance(tmp.columns, pd.MultiIndex) else tmp["Adj Close"]
                vol = tmp["Volume"] if isinstance(tmp.columns, pd.MultiIndex) else tmp["Volume"]
                adj_close[t] = ac.squeeze() if isinstance(ac, pd.DataFrame) and ac.shape[1] == 1 else ac
                volume_df[t] = vol.squeeze() if isinstance(vol, pd.DataFrame) and vol.shape[1] == 1 else vol
        # If ^TWO still missing, try OTC proxy ETF (e.g. 006201.TWO 元大富櫃50)
        otc_cols = [c for c in adj_close.columns if "TWO" in str(c) and "TWII" not in str(c)]
        if not otc_cols:
            print("Note: ^TWO has no data on Yahoo Finance for this range. Trying OTC proxy ETF 006201.TWO (元大富櫃50)...")
            tmp = yf.download(OTC_FALLBACK_TICKER, start=START_DATE, end=END_DATE, progress=False, auto_adjust=False)
            if not tmp.empty:
                ac = tmp["Adj Close"].squeeze() if isinstance(tmp.columns, pd.MultiIndex) else tmp["Adj Close"]
                adj_close[OTC_FALLBACK_TICKER] = ac
                vol = tmp["Volume"].squeeze() if isinstance(tmp.columns, pd.MultiIndex) else tmp["Volume"]
                volume_df[OTC_FALLBACK_TICKER] = vol
        adj_close = adj_close.dropna(how="all")
        volume_df = volume_df.dropna(how="all")

    # Align on common index (handle different trading days across assets)
    adj_close = adj_close.dropna(how="all").sort_index()
    common_idx = adj_close.dropna(how="any").index
    adj_close = adj_close.loc[common_idx]
    volume_df = volume_df.reindex(common_idx)

    # Column names: 2330.TW, ^TWII, ^TWO or 006201.TWO
    tsmc_col = [c for c in adj_close.columns if "2330" in str(c)][0]
    twii_col = [c for c in adj_close.columns if "TWII" in str(c)][0]
    otc_candidates = [c for c in adj_close.columns if ("TWO" in str(c) or "201" in str(c)) and "TWII" not in str(c)]
    if not otc_candidates:
        raise SystemExit("Could not obtain OTC index or proxy (^TWO or 006201.TWO). Check data availability.")
    otc_col = otc_candidates[0]

    validate_downloaded_data(adj_close, tsmc_col, twii_col, otc_col)

    # ---------- 2. Data Preprocessing ----------
    ret = adj_close[[tsmc_col, twii_col, otc_col]].pct_change().dropna()
    ret.columns = ["TSMC", "TWII", "OTC"]

    # ---------- 3. Defining Regimes ----------
    ret["Regime"] = "Other"
    ret.loc[(ret["TSMC"] >= NORMAL_LOW) & (ret["TSMC"] <= NORMAL_HIGH), "Regime"] = "Normal Day"
    ret.loc[ret["TSMC"] > SURGE_THRESHOLD, "Regime"] = "TSMC Surge Day"

    normal_mask = ret["Regime"] == "Normal Day"
    surge_mask = ret["Regime"] == "TSMC Surge Day"

    # ---------- 4. Correlation Analysis ----------
    corr_full = ret["TSMC"].corr(ret["OTC"])
    corr_normal = ret.loc[normal_mask, "TSMC"].corr(ret.loc[normal_mask, "OTC"])
    corr_surge = ret.loc[surge_mask, "TSMC"].corr(ret.loc[surge_mask, "OTC"]) if surge_mask.any() else np.nan

    print("\n" + "=" * 60)
    print("  Capital Crowding Effect — Correlation (TSMC vs OTC)")
    print("=" * 60)
    print(f"  Full sample correlation:     {corr_full:.4f}")
    print(f"  Normal Days correlation:     {corr_normal:.4f}")
    print(f"  TSMC Surge Days correlation: {corr_surge:.4f}")
    print("=" * 60)

    # ---------- 6. Statistical Summary (Bonus) ----------
    otc_normal_avg = ret.loc[normal_mask, "OTC"].mean()
    otc_surge_avg = ret.loc[surge_mask, "OTC"].mean() if surge_mask.any() else np.nan
    n_normal = normal_mask.sum()
    n_surge = surge_mask.sum()

    print("\n  OTC Index — Average Daily Return:")
    print(f"    Normal Days:     {otc_normal_avg*100:.4f}%  (n = {n_normal})")
    print(f"    TSMC Surge Days: {otc_surge_avg*100:.4f}%  (n = {n_surge})")
    print("=" * 60 + "\n")

    # ---------- 5. Visualization ----------
    fig, ax = plt.subplots(figsize=(10, 6))

    plot_df = ret[["TSMC", "OTC", "Regime"]].copy()
    plot_df["TSMC_pct"] = plot_df["TSMC"] * 100
    plot_df["OTC_pct"] = plot_df["OTC"] * 100

    # Plot "Other" days (optional, light gray) so full scatter is visible
    other_df = plot_df[plot_df["Regime"] == "Other"]
    if not other_df.empty:
        ax.scatter(other_df["TSMC_pct"], other_df["OTC_pct"], c="lightgray", alpha=0.4, s=20, label="Other", marker=".")

    for regime, label, color, marker in [
        ("Normal Day", "Normal Day", "steelblue", "o"),
        ("TSMC Surge Day", "TSMC Surge Day", "coral", "s"),
    ]:
        subset = plot_df[plot_df["Regime"] == regime]
        if subset.empty:
            continue
        ax.scatter(
            subset["TSMC_pct"],
            subset["OTC_pct"],
            c=color,
            label=label,
            alpha=0.6,
            s=30,
            marker=marker,
        )
        sns.regplot(
            data=subset,
            x="TSMC_pct",
            y="OTC_pct",
            scatter=False,
            color=color,
            line_kws={"linestyle": "-", "linewidth": 2},
            ax=ax,
        )

    ax.axvline(x=SURGE_THRESHOLD * 100, color="gray", linestyle="--", linewidth=1.5, label=f"Surge threshold ({SURGE_THRESHOLD*100:.1f}%)")
    ax.axhline(y=0, color="black", linestyle="-", linewidth=0.5)
    ax.set_xlabel("TSMC Daily Return (%)", fontsize=12)
    ax.set_ylabel("OTC Daily Return (%)", fontsize=12)
    ax.set_title("Capital Crowding Effect: TSMC vs OTC Index Daily Returns", fontsize=14)
    ax.legend(loc="best", fontsize=10)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    out_path = os.path.join(SCRIPT_DIR, "TSMC_OTC_crowding_scatter.png")
    plt.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Plot saved: {out_path}")

    return ret, corr_full, corr_normal, corr_surge


if __name__ == "__main__":
    main()

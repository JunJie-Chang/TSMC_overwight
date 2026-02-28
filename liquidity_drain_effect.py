"""
Liquidity Drain Effect (流動性枯竭效應) Validation
Analyze how extreme trading volume in TSMC (2330.TW) is associated with
reduced liquidity in small/mid-cap stocks (OTC index ^TWO) in Taiwan.

Note: Yahoo Finance often has no history for ^TWO. The script uses
006201.TWO (元大富櫃50 ETF) as OTC proxy when needed.

---
Model assumptions & definitions (模型基本假設與定義)
---
1. Proxy for turnover/capital flow: Proxy_Value = Adj Close × Volume.
   (Yahoo volume is in shares; price×volume proxies nominal turnover.)

2. TSMC Volume Dominance = TSMC_proxy / (TSMC_proxy + TWII_proxy).
   Interpretation: Among "TSMC + market index" flow, the share attributed to TSMC.
   Assumption: TWII volume approximates broad market activity; denominator is
   not full market (e.g. OTC excluded) so dominance is relative to listed market.

3. OTC Liquidity Ratio = OTC_proxy_today / OTC_proxy_20MA.
   Interpretation: Today's OTC turnover relative to its recent 20-day average.
   Ratio < 1 ⇒ OTC liquidity below recent trend; > 1 ⇒ above.

4. TSMC High-Drain Days: days when TSMC Volume Dominance is in the top 10%
   of the sample. Normal Days: the rest.
   Assumption: Extreme TSMC volume share reflects "drain" of attention/flow.

5. Liquidity drain hypothesis: On High-Drain days, OTC Liquidity Ratio tends
   to be lower (or at least not higher) than on Normal days, and correlation
   between TSMC Dominance and OTC Liquidity Ratio is negative.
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
TICKERS = ["2330.TW", "^TWII", "^TWO"]
OTC_FALLBACK_TICKER = "006201.TWO"
MA_WINDOW = 20
HIGH_DRAIN_PERCENTILE = 90  # Top 10% of TSMC Volume Dominance = High-Drain Days
CHART_YEARS = 2  # Last N years for dual-axis time series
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


def fetch_and_align_data():
    """Download Adj Close and Volume for TSMC, TWII, OTC; align on common dates."""
    print("Fetching data from Yahoo Finance...")
    raw = yf.download(
        TICKERS,
        start=START_DATE,
        end=END_DATE,
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )
    if raw.empty:
        raise SystemExit("No data downloaded.")

    adj_close = pd.DataFrame(index=raw.index)
    volume_df = pd.DataFrame(index=raw.index)

    if isinstance(raw.columns, pd.MultiIndex):
        if "Adj Close" in raw.columns.get_level_values(0):
            adj_close = raw["Adj Close"].copy()
        if "Volume" in raw.columns.get_level_values(0):
            volume_df = raw["Volume"].copy()
    else:
        for t in TICKERS:
            for col in raw.columns:
                c = str(col)
                if (t in c or t.replace("^", "") in c) and "Adj" in c:
                    adj_close[t] = raw[col]
                if (t in c or t.replace("^", "") in c) and "Vol" in c:
                    volume_df[t] = raw[col]

    if adj_close.shape[1] < 3:
        adj_close = pd.DataFrame(index=pd.DatetimeIndex([]))
        volume_df = pd.DataFrame(index=pd.DatetimeIndex([]))
        for t in TICKERS:
            tmp = yf.download(t, start=START_DATE, end=END_DATE, progress=False, auto_adjust=False)
            if not tmp.empty:
                ac = tmp["Adj Close"].squeeze() if isinstance(tmp.columns, pd.MultiIndex) else tmp["Adj Close"]
                vol = tmp["Volume"].squeeze() if isinstance(tmp.columns, pd.MultiIndex) else tmp["Volume"]
                adj_close[t] = ac
                volume_df[t] = vol
        otc_cols = [c for c in adj_close.columns if "TWO" in str(c) and "TWII" not in str(c)]
        if not otc_cols:
            print("Note: ^TWO unavailable. Using OTC proxy 006201.TWO (元大富櫃50)...")
            tmp = yf.download(OTC_FALLBACK_TICKER, start=START_DATE, end=END_DATE, progress=False, auto_adjust=False)
            if not tmp.empty:
                ac = tmp["Adj Close"].squeeze() if isinstance(tmp.columns, pd.MultiIndex) else tmp["Adj Close"]
                vol = tmp["Volume"].squeeze() if isinstance(tmp.columns, pd.MultiIndex) else tmp["Volume"]
                adj_close[OTC_FALLBACK_TICKER] = ac
                volume_df[OTC_FALLBACK_TICKER] = vol
        adj_close = adj_close.dropna(how="all")
        volume_df = volume_df.dropna(how="all")

    common_idx = adj_close.dropna(how="any").index.intersection(volume_df.dropna(how="any").index)
    common_idx = common_idx.sort_values()
    adj_close = adj_close.loc[common_idx].dropna(how="any")
    volume_df = volume_df.reindex(common_idx).ffill().bfill()
    volume_df = volume_df.loc[common_idx]

    tsmc_col = [c for c in adj_close.columns if "2330" in str(c)][0]
    twii_col = [c for c in adj_close.columns if "TWII" in str(c)][0]
    otc_candidates = [c for c in adj_close.columns if ("TWO" in str(c) or "201" in str(c)) and "TWII" not in str(c)]
    if not otc_candidates:
        raise SystemExit("Could not obtain OTC data (^TWO or 006201.TWO).")
    otc_col = otc_candidates[0]

    return adj_close, volume_df, tsmc_col, twii_col, otc_col


def main():
    adj_close, volume_df, tsmc_col, twii_col, otc_col = fetch_and_align_data()
    validate_downloaded_data(adj_close, tsmc_col, twii_col, otc_col)

    # ---------- 2. Proxy Value & Liquidity Indicators ----------
    # Proxy_Value = Adj Close * Volume (turnover/capital flow proxy)
    proxy_tsmc = adj_close[tsmc_col] * volume_df[tsmc_col]
    proxy_twii = adj_close[twii_col] * volume_df[twii_col]
    proxy_otc = adj_close[otc_col] * volume_df[otc_col]

    # TSMC Volume Dominance = TSMC proxy / (TSMC + TWII proxy)
    total_market_proxy = proxy_tsmc + proxy_twii
    tsmc_dominance = proxy_tsmc / total_market_proxy.replace(0, np.nan)

    # OTC 20MA proxy & OTC Liquidity Ratio
    otc_proxy_20ma = proxy_otc.rolling(MA_WINDOW, min_periods=MA_WINDOW).mean()
    otc_liquidity_ratio = proxy_otc / otc_proxy_20ma

    df = pd.DataFrame({
        "tsmc_dominance": tsmc_dominance,
        "otc_liquidity_ratio": otc_liquidity_ratio,
    }, index=adj_close.index).dropna(how="any")

    # ---------- 3. Regimes ----------
    threshold_90 = df["tsmc_dominance"].quantile(HIGH_DRAIN_PERCENTILE / 100)
    df["Regime"] = "Normal Day"
    df.loc[df["tsmc_dominance"] >= threshold_90, "Regime"] = "TSMC High-Drain Day"

    high_drain_mask = df["Regime"] == "TSMC High-Drain Day"
    n_high = high_drain_mask.sum()
    n_normal = (~high_drain_mask).sum()

    # ---------- 4. Statistical Analysis ----------
    avg_ratio_high = df.loc[high_drain_mask, "otc_liquidity_ratio"].mean()
    avg_ratio_normal = df.loc[~high_drain_mask, "otc_liquidity_ratio"].mean()
    corr = df["tsmc_dominance"].corr(df["otc_liquidity_ratio"])

    print("\n" + "=" * 60)
    print("  Liquidity Drain Effect — Statistical Results")
    print("=" * 60)
    print(f"  TSMC Volume Dominance threshold (top 10%): >= {threshold_90:.4f}")
    print(f"  OTC Liquidity Ratio (today / 20MA):")
    print(f"    Normal Days:           {avg_ratio_normal:.4f}  (n = {n_normal})")
    print(f"    TSMC High-Drain Days:  {avg_ratio_high:.4f}  (n = {n_high})")
    print(f"  Difference (High-Drain − Normal): {avg_ratio_high - avg_ratio_normal:+.4f}")
    if avg_ratio_high < avg_ratio_normal:
        print("  → OTC liquidity tends to be BELOW its recent trend on TSMC high-drain days.")
    else:
        print("  → OTC liquidity on high-drain days vs normal: see difference above.")
    print(f"  Correlation (TSMC Dominance vs OTC Liquidity Ratio): {corr:.4f}")
    print("=" * 60 + "\n")

    # ---------- 5. Visualization ----------
    cut_off = (pd.Timestamp.now() - pd.DateOffset(years=CHART_YEARS)).strftime("%Y-%m-%d")
    plot_df = df.loc[df.index >= cut_off].copy()

    fig1, ax1 = plt.subplots(figsize=(12, 5))
    ax1.fill_between(plot_df.index, plot_df["tsmc_dominance"], alpha=0.4, color="steelblue", label="TSMC Volume Dominance")
    ax1.set_ylabel("TSMC Volume Dominance", color="steelblue", fontsize=11)
    ax1.tick_params(axis="y", labelcolor="steelblue")
    ax1.set_ylim(0, plot_df["tsmc_dominance"].max() * 1.1)

    ax2 = ax1.twinx()
    ax2.plot(plot_df.index, plot_df["otc_liquidity_ratio"], color="coral", linewidth=1.2, label="OTC Liquidity Ratio")
    ax2.axhline(y=1.0, color="gray", linestyle="--", linewidth=1, label="Baseline (1.0)")
    ax2.set_ylabel("OTC Liquidity Ratio", color="coral", fontsize=11)
    ax2.tick_params(axis="y", labelcolor="coral")
    ax2.set_ylim(plot_df["otc_liquidity_ratio"].min() * 0.95, plot_df["otc_liquidity_ratio"].max() * 1.05)

    ax1.set_xlabel("Date", fontsize=11)
    ax1.set_title("Liquidity Drain: TSMC Volume Dominance vs OTC Liquidity Ratio (Last {} Years)".format(CHART_YEARS), fontsize=12)
    ax1.legend(loc="upper left", fontsize=9)
    ax2.legend(loc="upper right", fontsize=9)
    ax1.grid(True, alpha=0.3)
    plt.tight_layout()
    path1 = os.path.join(SCRIPT_DIR, "liquidity_drain_dual_axis.png")
    plt.savefig(path1, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Dual-axis chart saved: {path1}")

    # Scatter: TSMC Dominance vs OTC Liquidity Ratio + regression
    fig2, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(df["tsmc_dominance"], df["otc_liquidity_ratio"], alpha=0.4, s=20, c="steelblue", edgecolors="none")
    sns.regplot(data=df, x="tsmc_dominance", y="otc_liquidity_ratio", scatter=False, color="coral", line_kws={"linewidth": 2}, ax=ax)
    ax.axhline(y=1.0, color="gray", linestyle="--", linewidth=1, alpha=0.7)
    ax.set_xlabel("TSMC Volume Dominance", fontsize=12)
    ax.set_ylabel("OTC Liquidity Ratio", fontsize=12)
    ax.set_title("Liquidity Drain: TSMC Dominance vs OTC Liquidity Ratio (Full Sample)", fontsize=12)
    ax.legend([f"Regression (ρ = {corr:.3f})"], loc="best", fontsize=10)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    path2 = os.path.join(SCRIPT_DIR, "liquidity_drain_scatter.png")
    plt.savefig(path2, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Scatter plot saved: {path2}")

    return df, avg_ratio_normal, avg_ratio_high, corr


if __name__ == "__main__":
    main()

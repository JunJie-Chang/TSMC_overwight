# TSMC overweight research

## Capital Crowding Effect（資金排擠效應）— 運作邏輯

腳本驗證：當台積電出現明顯上漲時，資金是否被吸往權值股，導致櫃買／中小型股表現受影響。

1. **資料取得**  
   用 Yahoo Finance 下載台積電（2330.TW）、加權指數（^TWII）、櫃買指數（^TWO）的日線。若 ^TWO 無資料，則改用元大富櫃50 ETF（006201.TW）作為櫃買代理。取 Adj Close 與 Volume，對齊到三檔共同的交易日。

2. **報酬與狀態分類**  
   計算日報酬（pct_change）。依台積電單日報酬定義三種狀態：  
   - **Normal Day**：台積電報酬介於 -2%～+2%  
   - **TSMC Surge Day**：台積電報酬 > +2.5%  
   - **Other**：其餘（例如大跌或介於 2%～2.5%）

3. **相關性分析**  
   分別在「全樣本」「一般日」「台積電大漲日」三種樣本下，計算台積電與 OTC（櫃買或富櫃50）日報酬的相關係數，觀察大漲日時兩者連動是否改變。

4. **統計摘要**  
   在一般日與大漲日分別計算 OTC 平均日報酬與樣本數，用來比較兩種情境下櫃買／中小型股的平均表現。

5. **視覺化**  
   畫出台積電日報酬（X）vs OTC 日報酬（Y）的散點圖，依狀態上色（灰／藍／珊瑚），並對「一般日」與「大漲日」各畫一條迴歸線；圖檔輸出為 `TSMC_OTC_crowding_scatter.png`。

---

## Liquidity Drain Effect（流動性枯竭效應）— 運作邏輯

腳本驗證：當台積電成交量極端放大時，是否伴隨櫃買／中小型股流動性相對變差。

1. **資料取得**  
   用 Yahoo Finance 下載台積電（2330.TW）、加權指數（^TWII）、櫃買指數（^TWO）的 Adj Close 與 Volume。若 ^TWO 無資料，則改用元大富櫃50 ETF（006201.TWO）作為櫃買代理。對齊到三檔共同的交易日。

2. **代理變數與指標定義**  
   - **Proxy_Value** = Adj Close × Volume，作為成交額／資金流代理。  
   - **TSMC Volume Dominance** = TSMC_proxy／(TSMC_proxy ＋ TWII_proxy)，表示在「台積電＋大盤」資金流中台積電佔比。  
   - **OTC Liquidity Ratio** = 當日 OTC_proxy／OTC_proxy 的 20 日均線；＜1 表示櫃買流動性低於近期趨勢，＞1 表示高於。

3. **狀態分類**  
   以 TSMC Volume Dominance 的 90 分位數為門檻：  
   - **TSMC High-Drain Day**：Dominance ≥ 門檻（前 10%）。  
   - **Normal Day**：其餘交易日。

4. **統計分析**  
   分別計算「一般日」與「高枯竭日」的 OTC Liquidity Ratio 平均與樣本數，並計算兩者差異；另計算 TSMC Dominance 與 OTC Liquidity Ratio 的相關係數。

5. **視覺化**  
   - 雙軸時間序列圖（最近 2 年）：左軸 TSMC Volume Dominance、右軸 OTC Liquidity Ratio，圖檔為 `liquidity_drain_dual_axis.png`。  
   - 散點圖：TSMC Dominance（X）vs OTC Liquidity Ratio（Y），含迴歸線與相關係數，圖檔為 `liquidity_drain_scatter.png`。

# Laws of Valid Backtesting: Data Partitioning and Bias Prevention (guardian audit notes)

Research basis: ~12 searches/fetches. Several primary PDFs (Wikipedia, escholarship, IBKR) failed to fetch, so most "Cited Findings" rest on search-result summaries of primary sources. Items marked "(background)" in Inferences come from standard literature (AFML, Pardo, Aronson, Chan) and were NOT verified in this session. Treat them as recommended defaults, not cited facts.

## 1. IS / Validation / OOS (holdout) partitioning

### Takeaway
Split chronologically (never shuffled), tune only on IS(+validation), and treat the final holdout as sealed and single-use. The sources found here do not prescribe exact percentages, so the proportions below are conventional defaults.

### Cited Findings
- Walk-forward style validation: optimize on a window, test on the next unseen window, roll forward, and report only the out-of-sample results — [DEV Community backtest pitfalls](https://dev.to/quantscrips/5-backtesting-mistakes-that-cost-traders-thousands-4icg) (secondary source).
- A holdout/OOS test is not a cure for multiple testing: if a backtest does not report how many configurations were tried, the overfitting risk cannot be assessed — [Bailey et al., Pseudo-Mathematics and Financial Charlatanism (summary)](https://phys.org/news/2014-04-pseudo-mathematics-financial-charlatanism.pdf); [PBO paper](https://papers.ssrn.com/abstract=2326253).
- Harvey & Liu: the Sharpe haircut for multiple testing is nonlinear (marginal Sharpe ratios are penalized heavily, very high ones moderately); a flat "50% haircut" rule of thumb is argued to be wrong — [Harvey & Liu, Backtesting](https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF).
- Out-of-sample decay: one study reports the applicable haircut on published anomalies decreases by roughly 50% per decade (secondhand via search summary; not verified) — [Harvey & Liu search result set](https://arxiv.org/pdf/2105.01380).

### Inferences
- (background) Default split for a single strategy family: IS (train/optimize) ~50-60%, validation ~20% (model/param selection, early stopping), final OOS holdout ~20-30%, all contiguous in time with OOS strictly the latest data. Use walk-forward instead of one fixed IS when regimes drift.
- (background) Gap between segments: leave a purge/embargo gap (see section 2) between IS->validation->OOS if labels/holding periods overlap.
- (background) Seal rule: OOS data is not loaded, plotted, summarized, or used in any feature/threshold/universe/regime decision until the strategy spec (code hash, params, K log) is frozen.
- (background) Single-use rule: OOS is evaluated once per frozen candidate. Any re-run after a code/param/filter change driven by OOS results converts it into validation data. Then a new, later holdout (or forward paper trading) is needed.
- What counts as touching OOS (audit checklist): (1) computing stats/plots over full-sample df before the split; (2) fitting scalers/PCA/regime models/thresholds/quantile cut-offs on full data; (3) choosing universe/instruments/start date knowing OOS outcome; (4) param sweeps whose objective includes OOS bars; (5) re-running after "just a small fix" that was motivated by OOS drawdown; (6) feature selection using full-sample correlation to target; (7) reporting best of several OOS runs; (8) random split (`train_test_split(shuffle=True)`) on time series.
- Red flags in code: `train_test_split` without `shuffle=False`; `KFold(shuffle=True)`; split dates defined after looking at the equity curve; a function that returns metrics on "all" and "oos" within the same optimization loop; OOS Sharpe > IS Sharpe by a wide margin (suspect leakage); OOS reported only for the winning config.

### Gaps
- No primary source found in this session giving exact IS/val/OOS percentages; (background) proportions above are convention. Pardo's walk-forward efficiency guidance (e.g., OOS/IS annualized return ratio > ~50-60%) and Aronson's rules were not retrieved.

## 2. Purging and embargo (López de Prado)

### Takeaway
Purging removes training observations whose label horizon overlaps the test period; embargo adds a buffer after the test set to block leakage from serially correlated adjacent samples. Needed whenever labels span multiple bars (triple-barrier, N-bar forward returns, multi-bar holding).

### Cited Findings
- Purging removes training samples whose label horizon overlaps the test period; embargoing is applied to prevent leakage from immediately adjacent samples. Purged CV was developed in 2017 by López de Prado; book reference is *Advances in Financial Machine Learning* (2018), purge/embargo material in Chapter 7, CPCV in Chapter 12 — [Wikipedia: Purged cross-validation](https://en.wikipedia.org/wiki/Purged_cross-validation); [IBKR Quant News](https://www.interactivebrokers.com/campus/ibkr-quant-news/cross-validation-in-finance-purging-embargoing-combination/) (both seen only via search snippets; secondary).
- Reference implementations exist: `purgedcv` (PyPI), `skfolio` (CPCV), `fynance` — [purgedcv](https://pypi.org/project/purgedcv/0.0.4/), [fynance docs](https://fynance.readthedocs.io/en/latest/generated/fynance.data.combinatorial_purged_cv.html).

### Inferences
- (background, AFML ch.7) Rule: a training sample i with label spanning [t_i, t1_i] must be dropped if t1_i >= test-start (purge) and if t_i falls within the embargo after test-end.
- (background) Embargo size: AFML suggests a small fraction of total bars, ~1% of T (h ~ 0.01T) as a starting point; scale up to at least the max label horizon / the feature autocorrelation decay length (e.g., longest lookback of any feature used as sample input). For daily strategies holding N days, embargo >= N bars.
- (background) Needed also for IS->validation->OOS boundaries when positions/labels cross the boundary: drop trades opened before the boundary whose exit is after it (or drop the last `horizon` bars of the earlier segment).
- Red flags: CV folds with label horizon > 1 bar and no purge; rolling-window features (e.g., 200-bar MA) computed across the fold boundary then used in a test fold without gap (the test fold's first features reuse train data - mild; train samples whose forward label reaches into test - severe); sklearn `TimeSeriesSplit` used with overlapping labels and gap=0.

### Gaps
- Exact embargo-percentage text from AFML not verified (fetches failed).

## 3. CPCV and why standard k-fold fails

### Takeaway
Shuffled k-fold breaks temporal order and leaks overlapping/serially correlated information; a single walk-forward path gives one noisy estimate. CPCV holds out all combinations of groups to produce many OOS backtest paths, giving a distribution of performance and enabling PBO/DSR estimates.

### Cited Findings
- CPCV splits [0,T) into contiguous groups; for each combination of test groups, the remainder is purged/embargoed and used as training; the result is multiple OOS paths and a distribution of performance metrics instead of a single estimate — [Wikipedia: Purged cross-validation](https://en.wikipedia.org/wiki/Purged_cross-validation) (via search summary); [skfolio-based paper](https://arxiv.org/pdf/2407.17645).
- Probability of Backtest Overfitting (PBO) uses combinatorially symmetric CV on the matrix of trial returns — [Bailey et al., PBO](https://papers.ssrn.com/abstract=2326253).

### Inferences
- (background) With N groups and k test groups: number of splits = C(N,k); number of paths = C(N,k)*k/N. Common choices N=6,k=2 -> 15 splits, 5 paths.
- (background) Why k-fold fails: (1) IID assumption violated (serial correlation, volatility clustering); (2) overlapping labels leak across folds; (3) shuffling lets training use post-test data (future); (4) a single historical path gives one realization -> high variance, easy to overfit.
- Red flags: `cross_val_score(cv=5)` default on financial features; shuffled folds; reporting mean CV score as "OOS performance" while hyperparameters were chosen on the same folds (nested CV needed).

### Gaps
- Exact formulas not verified from the primary text in this session.

## 4. Catalogue of biases with code-level symptoms

### Takeaway
Most invalid backtests are look-ahead or selection leaks, detectable by code patterns: same-bar signal+fill, missing shift, centered/full-sample statistics, restated or today's-universe data.

### Cited Findings
- Look-ahead = using information not available at simulated decision time. Fix: time-stamp every input with its first public release and only use after that stamp; restatements can silently overwrite history so even a point-in-time join can leak — [DEV Community: lookahead in fundamental data](https://dev.to/tradevodata/your-backtest-saw-the-future-lookahead-bias-in-fundamental-data-measured-across-313562-rows-4cba); [DEV Community: data biases](https://dev.to/pickuma/why-your-backtest-is-lying-to-you-data-biases-that-ruin-equity-research-22hd) (practitioner blogs; secondary).
- Survivorship bias: building a universe from today's constituents; fix is a point-in-time universe including later-failed/delisted names. Free sources drop delisted tickers' history — [DEV Community: survivorship vs lookahead](https://dev.to/tradevodata/survivorship-bias-vs-lookahead-bias-the-two-silent-backtest-killers-pmm); [wid-blog case study](https://wid-blog.github.io/en/posts/daily/investment/backtest-pitfalls-case-study/).
- Look-ahead benchmark bias is not removed even with survivorship-free databases (it reflects additional constraints on ranking) — [arXiv 0810.1922](https://arxiv.org/pdf/0810.1922).
- Futures: never compute percentage returns or cross-market ratios on difference (Panama) back-adjusted series since price levels are fictitious; contract rolls must be handled explicitly; adjusted free price data use today's adjustment factors applied backward over history — [DEV Community: backtesting mistakes](https://dev.to/quantscrips/5-backtesting-mistakes-that-cost-traders-thousands-4icg) and [DEV Community: 6 ways future data leaks](https://dev.to/matthieu_david_9bfe2b8e4f/your-backtest-is-lying-to-you-6-ways-future-data-leaks-in-5d9m) (secondary; the search found little detail on ratio vs difference adjustment mechanics).
- QuanterLab documents using point-in-time S&P 500 membership and a tune-then-judge-on-unseen-years design as its anti-overfit approach — [QuanterLab MCP description](https://quanterlab.com) (from this environment's MCP instructions; vendor claim).

### Inferences
Checklist of code-level symptoms (background unless stated):
- Same-bar fill: signal from `close[t]` and entry at `close[t]` (or `open[t]`-based signal filled at `open[t]` is fine only if the signal uses data up to `t-1`). Rule: signal at bar t close -> earliest fill at bar t+1 open (or t close only if explicit MOC order with signal computed pre-close). Symptom: `signal = close > ma; pnl = signal * ret` with no `.shift(1)` on `signal`.
- Missing shift: `df['pos'] = df['signal']` then `df['ret']*df['pos']` -> must be `pos.shift(1)`. Diagnostic: Sharpe collapses/changes drastically when position is lagged one extra bar -> suspicious.
- Centered windows: `rolling(window, center=True)`; `scipy` filters (`savgol`, `filtfilt`), `gaussian_filter`, `pandas.interpolate` across gaps, `bfill`, `shift(-n)` for features, zigzag/pivot/fractal indicators that confirm later but are plotted at the pivot bar, `.resample()` bar labeled by period start with close value assigned to start (higher-timeframe leakage: use closed/label='right' and shift by one HTF bar).
- Full-data fitting: `StandardScaler().fit(X)` on all rows, PCA, z-score with full-sample mean/std, min/max normalization, quantile thresholds, HMM/GMM regime fits, hyperparameter search on full data, `df.rank(pct=True)` across entire history. Fix: fit on train only (or expanding window), transform later.
- Revised data: fundamentals/macro (GDP, payrolls), restated earnings, index constituent lists, analyst estimates -> need as-of (vintage) tables; use release timestamp, not period-end date. Add reporting lag.
- Survivorship: ticker list from current index/ETF holdings; delisted names missing; delisting returns omitted (-30%/-100% on bankrupt). Use PIT constituents.
- Timezone/session: mixing UTC and exchange local timestamps; daily bars labeled by close time vs open time; DST shifts; joining intraday data of different venues without alignment; using the daily high/low for decisions before they are known intraday; FX "daily close" at 17:00 NY vs 00:00 UTC; holidays with partial sessions; merging on date when one series is next-day-published (e.g., VIX close vs equity close).
- Corporate actions: unadjusted prices produce fake gaps at splits/dividends; using adjusted close for signals but unadjusted for fills (or vice versa); ex-dividend capture; adjustment factors computed with future data (full-history adjustments are fine for returns but not for absolute-price rules such as "price > $5" or round-number levels).
- Futures: roll on expiry vs volume/OI-based roll known in real time (roll date chosen with hindsight = bias); back-adjusted levels can go negative; difference vs ratio adjustment affects return calcs; roll costs and calendar spread slippage omitted; continuous contract used for fills though only the front contract trades; contract multipliers/tick sizes/margin changes over time.
- Selection/data-snooping: many rules/params/instruments tried, only the best reported; "optimize on everything then split"; iterating on OOS. See section 5.
- Execution assumptions: limit orders assumed filled when price merely touches; stop fills at the exact stop price in gaps (should be next open when gapped through); intrabar order of high/low unknown (SL and TP both hit in the same bar - conservative assumption: assume stop first); trading at the daily close with signals that need the close; zero latency.
- Statistical symptoms: Sharpe > ~3 on daily non-HFT strategy, win rate > 80% with no tail risk, equity curve smooth with no drawdown, OOS >= IS, performance vanishing after an extra 1-bar lag, results highly sensitive to a single parameter (needle-peak rather than plateau).

### Gaps
- No primary source retrieved for futures roll mechanics, timezone-handling standards, or corporate-action adjustment conventions; those bullets are background knowledge (Chan, QuantConnect docs), unverified here.

## 5. Trial counting and the Deflated Sharpe Ratio

### Takeaway
Every configuration evaluated (parameters, features, instruments, timeframes, code variants, discarded ideas) is a trial. The number of trials K drives the expected maximum Sharpe under the null; the DSR deflates the observed Sharpe for K, non-normality, and sample length.

### Cited Findings
- DSR corrects for selection bias under multiple testing and non-normal returns; not controlling for number of trials leads to over-optimistic expectations — [Bailey & López de Prado, Deflated Sharpe Ratio (SSRN 2460551)](https://papers.ssrn.com/abstract=2460551).
- With more than one trial, the expected max Sharpe exceeds the expected Sharpe of a single random trial; published backtests almost never report the number of trials — [SSRN 2460551](https://papers.ssrn.com/abstract=2460551).
- Effective number of independent trials (rather than raw count) can be estimated by clustering similar strategies (López de Prado, 2018) — [Wikipedia: Deflated Sharpe ratio](https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio) (via search summary).
- Minimum Backtest Length: approximately MinBTL ~ 2 ln(N) / E[max SR]^2 (secondhand approximation; SR annualized, years) — [Bailey et al. via search summary](https://escholarship.org/content/qt95t7k79q/qt95t7k79q.pdf).
- Heuristic from the authors: with only 5 years of daily data, no more than 45 strategy variations should be tried; with 2 years, no more than 7 — [Pseudo-Mathematics and Financial Charlatanism](https://phys.org/news/2014-04-pseudo-mathematics-financial-charlatanism.pdf) (confirmed via secondary summaries).
- MinTRL (minimum track record length) is a different measure, independent of N: length needed for observed SR to differ from zero at confidence 1-alpha — [search summary of Bailey & López de Prado](https://papers.ssrn.com/abstract=2460551).
- Multiple-testing hurdle: new factors need t-stat > 3.0 (not 2.0); most claimed findings are probably false; 316 factors catalogued — [Harvey, Liu & Zhu (NBER w20592)](https://nber.org/papers/w20592); [RFS 2016](https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:1:p:5-68.).
- Harvey & Liu convert SR to t-ratio, apply multiple-testing adjustment, convert back; haircut depends on assumed number of tests — [Harvey & Liu, Backtesting](https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF).
- A tool for this exists in this environment: TradingCalc `workflow_run_dsr` (deflated Sharpe) and `workflow_run_sharpe_stats`.

### Inferences
- (background) DSR formula: DSR = Phi( (SR_hat - SR0) * sqrt(T-1) / sqrt(1 - g3*SR_hat + ((g4-1)/4)*SR_hat^2) ), with SR0 = sqrt(V[SR_k]) * ((1-gamma)*Phi^-1(1-1/K) + gamma*Phi^-1(1-1/(K*e))), gamma = Euler-Mascheroni ~0.5772, g3 skew, g4 kurtosis, SR per-period (not annualized). Accept if DSR >= 0.95 (conventional).
- Logging protocol for the guardian: maintain an append-only `trials.jsonl` with: trial_id, timestamp, code hash/git commit, data range, instrument(s), timeframe, full param dict, feature set, seed, objective value, IS/val metrics, return series hash (store daily returns for PBO/DSR clustering), and a flag `reported` (selected or not). K = count of all rows touching the same hypothesis family, including abandoned ideas, manual tweaks, and failed runs after seeing results. Never delete rows. Grid of 10x10 params = 100 trials, not 1.
- Count also: indicator choices, entry/exit variants, filters added after inspecting results, markets tried, and timeframe changes. Use effective K (clustering by return correlation) only as a documented lower bound; report both raw and effective K.
- Red flags: no trial log; "we only ran the best config" claims; optimizer with `n_trials` > 1 but K reported as 1; selecting the best of several instruments without counting them; Sharpe reported without T, skew, kurtosis.
- Audit thresholds (conventional, background): DSR >= 0.95; PBO < 0.5 (lower is better; many practitioners want < 0.2-0.3); t-stat >= 3.0 for new discovery-style claims (cited above).

### Gaps
- DSR/SR0 formulas and MinBTL exact form not verified against primary text (PDF fetch returned binary). Verify before hard-coding.

## 6. Realistic friction (costs)

### Takeaway
Backtests must include commission, half-spread, slippage, market impact when size is non-trivial, financing/borrow, and be tested under harsher-than-expected costs. No authoritative standard; defaults below are starting points.

### Cited Findings
- Better to overestimate slippage and commissions; if still profitable under worse assumptions, the chance of success increases — [DEV Community: realistic backtesting](https://dev.to/27sphere/realistic-backtesting-how-to-properly-account-for-slippage-and-fees-2mji) (practitioner blog).
- Common implementation: charge half the quoted spread per side (e.g., 5 bps spread -> 2.5 bps per fill) — [RustyBT slippage docs](https://rustybt.readthedocs.io/en/latest/api/order-management/transaction-costs/slippage/).
- Square-root impact: cost ~ eta * sigma * sqrt(volume / ADV); example: 25% participation, 2% vol, eta=0.5 -> ~50 bps; fixed slippage OK only for tiny size vs ADV, impact model needed above roughly 5% ADV (the guide's own heuristic) — [Vibe-Trading execution model](https://tessl.io/registry/skills/github/HKUDS/Vibe-Trading/execution-model); [LuxAlgo: execution cost modeling](https://www.luxalgo.com/library/concept/execution-cost-modeling/).
- Model extra adverse slippage in fast markets; replace assumptions with measured live/paper fills when available — [LuxAlgo](https://www.luxalgo.com/library/concept/execution-cost-modeling/).

### Inferences (background; conservative defaults, adjust per venue)
- Liquid US large-cap equities/ETFs: commission as per broker (>= $0.005/share or 0.5-1 bp) + 1-2 bps half-spread + 1-3 bps slippage per side; small caps: 5-20 bps per side.
- Index futures (ES/NQ): 1 tick slippage per side + commission/exchange fees ~$1-2.5/contract/side; other futures: 1-2 ticks; add roll costs.
- FX majors: spread 0.5-1.5 pips + 0.2-0.5 pip slippage; include swap/rollover for held positions.
- Crypto (spot/perp): taker fee 4-10 bps, spread/slippage 2-10 bps on majors, funding rate cost for perps.
- Shorting: borrow fee 0.3-1% annualized for easy-to-borrow, 5%+ for hard-to-borrow; apply to notional short; also no shorting of unborrowable names; dividends owed.
- Stress test: re-run with 2x costs; edge should survive (profit factor > 1, Sharpe still positive). Edge per trade should exceed round-trip cost by a safe multiple (e.g., >= 3x).
- Red flags: zero-cost default; commissions only; fills at mid; no cost on stop-outs (stops typically get worse fills); constant slippage regardless of volatility/volume; turnover not reported; capacity not estimated; market orders at the close in illiquid names.

### Gaps
- No peer-reviewed source on specific default bps values was retrieved; numbers above are rule-of-thumb. Market impact coefficient (eta) is instrument-specific.

## 7. Minimum sample size heuristics

### Takeaway
Sample requirements scale with the number of trials and the Sharpe ratio targeted; few sources give hard numbers, and the most-cited ones tie length to trial count.

### Cited Findings
- 5 years of daily data supports at most ~45 variations; 2 years at most ~7 — [Bailey et al.](https://phys.org/news/2014-04-pseudo-mathematics-financial-charlatanism.pdf).
- MinBTL grows with ln(N) and shrinks with the square of the target Sharpe — [Bailey et al.](https://escholarship.org/content/qt95t7k79q/qt95t7k79q.pdf) (formula secondhand).
- MinTRL gives the track length at which an observed SR is significantly > 0 given skew/kurtosis — [SSRN 2460551](https://papers.ssrn.com/abstract=2460551).

### Inferences (background)
- Trades: >= 100 trades per tested rule as a bare minimum for IS (Pardo/Aronson-style: ~30 is the statistical floor for any mean estimate; prefer 200-300+); >= 30-50 OOS trades. Parameters per trade-count: >= 10-20 trades per free parameter (degrees-of-freedom heuristic).
- Years / regimes: >= 5-10 years of data spanning at least one bull, one bear/crash and one sideways/high-vol regime (e.g., includes 2008, 2020, 2022 for equities); for intraday strategies, at least several hundred trading days. OOS should cover >= 1 distinct regime if possible.
- Compute the t-stat of mean trade/daily return; require >= 3 (cited above for discovery claims) when K is large, else >= 2 with DSR check.
- Red flags: total trades < 30; one outlier trade >30% of total profit; profit concentrated in a single year/regime; parameters >= trades/10; OOS span shorter than ~6 months for daily strategies.

### Gaps
- Pardo (Evaluation and Optimization of Trading Strategies), Aronson (Evidence-Based Technical Analysis) and Chan books could not be retrieved; their specific minimum-trade rules are not cited here.

## Guardian audit checklist (condensed, actionable)

1. Chronology: IS < validation < OOS, no shuffling, gaps/purge >= label horizon, embargo applied.
2. OOS sealed, evaluated once per frozen spec; check trial log shows no OOS-informed changes.
3. Signal lag: every signal shifted >= 1 bar; fills at next open (or conservative); lag-sensitivity test passes.
4. No centered windows, no negative shifts, no full-sample fitting, no bfill; scalers/models fit on train only.
5. PIT data: constituents, fundamentals with release timestamps, vintage macro; delistings included.
6. Corporate actions and futures rolls handled with real-time-knowable rules; no ratio/difference misuse.
7. Timezones/sessions aligned; higher-timeframe bars use only completed bars.
8. K logged (raw and effective); DSR/PBO computed; Sharpe reported with T, skew, kurtosis; t >= 3 for discovery claims.
9. Costs included (commission + spread + slippage + impact + financing/borrow); survives 2x costs.
10. Sample: enough trades/years/regimes; no single-trade or single-year dependence; parameter plateau not needle.
11. Prefer CPCV/walk-forward distribution over a single path; report the distribution.
12. Sanity: Sharpe > 3 daily-bar strategy, OOS > IS, or perfectly smooth equity => treat as leak until proven otherwise.

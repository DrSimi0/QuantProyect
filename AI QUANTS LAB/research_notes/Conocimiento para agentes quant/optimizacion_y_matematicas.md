# Optimization without overfitting (A) and correct performance-metric math (B): notes for "optimizer" and "math verifier" agents

Provenance legend. "Cited" = read this session from the URL given. "Inference/standard" = textbook formula from the author's background knowledge (Lo 2002, Bailey & Lopez de Prado 2014, Bacon, Thorp, Pardo, Chan); the primary PDFs could not be text-extracted this session, so verify exact constants against the papers before hard-coding. Date of research: 2026-12-01.

---

## A1. Degrees of freedom vs number of trades; how many free parameters

### Takeaway
No source fetched gives a hard rule. Use the heuristics in Inferences (about 1 parameter per 30-50+ independent trades, 2-5 params total), and always budget the count of trials K, not just parameters.

### Cited Findings
- Bailey et al. frame a Minimum Backtest Length (MinBTL) as a function of the number of configurations tried; the more trials, the longer the backtest needed to rule out a spurious best Sharpe — [Probability of Backtest Overfitting (SSRN)](https://papers.ssrn.com/abstract=2326253); [eScholarship PDF](https://escholarship.org/content/qt4w1110bb/qt4w1110bb.pdf) (formula not extracted; see Gaps).
- The Sharpe-estimate variance used in DSR work is V = (1 + SR^2/2)/(T-1) (IID Gaussian, Lo 2002), so noise on SR shrinks only as 1/sqrt(T) — [search summary of DSR literature](https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio) (page 404'd on fetch; taken from search snippet; treat as secondary).

### Inferences
- Rules of thumb (Pardo/Chan style, not verified this session): at least 30 trades per free parameter as an absolute floor, preferably 50-100; total tunable parameters 2-5 per strategy; fewer than ~100 trades total means no optimization at all, only fixed economically-motivated parameters. Count the effective parameters including: indicator lengths, thresholds, stop/target multipliers, time filters, symbol/timeframe choice, and choice of which rule variant to use (all multiply K).
- Statistical power check: SE(annual SR) ~ sqrt((1+SR^2/2)/Y) with Y years. With Y=3, SR=1: SE ~ 0.65. A "SR 1.5" over 3 years is within 1 SE of 0.85 and cannot be distinguished from modest skill. Require t-stat = SR_annual*sqrt(Y) comfortably > 2 BEFORE deflation, then deflate.
- Trade count must be independent trades (overlapping positions, scaled entries and pyramids are one bet).

### Gaps
- No primary-source numeric rule for parameters per trade; the 30-per-parameter figure is practitioner folklore, not verified.
- MinBTL exact formula not extracted. From memory only: MinBTL ~ 2*ln(N)/E[max_N]^2 (years, with annualized SR) — verify in the paper.

---

## A2. Search method (grid vs random vs Bayesian/TPE) and objective function

### Takeaway
Optuna TPE is a reasonable sampler, but it only finds optima faster; it does nothing for overfitting. Whatever the sampler, the objective should be robust (neighborhood-smoothed, penalized, multi-fold), and every trial counts toward K.

### Cited Findings
- Optuna TPESampler: n_startup_trials=10 (pure random for first 10 trials), multivariate auto-enabled for single-objective, seed=None by default (set a seed for reproducibility), constant_liar=True. TPE fits one density to the best trials and one to the rest and picks values maximizing their ratio — [Optuna TPESampler docs](https://optuna.readthedocs.io/en/stable/reference/samplers/generated/optuna.samplers.TPESampler.html).
- QuantStats Sharpe/Sortino/CAGR conventions (used when judging objectives) are detailed in section B — [quantstats stats.py](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).

### Inferences
- Grid: exhaustive, gives a full surface for plateau analysis, K = product of grid sizes. Random: better coverage per trial in high dimensions (Bergstra-Bengio argument), K = chosen budget. TPE: sample-efficient but concentrates trials around the peak, which biases the local surface picture; use it to locate regions, then do a separate coarse grid/random map for plateau checks.
- Objective choice (rank from worst to best): net profit (ignores risk, rewards few huge trades) < raw Sharpe (rewards low trade count, noise) < Calmar/MAR (max DD is a single-event statistic, very noisy) < robust composites. Recommended: objective = median (or 25th percentile) across walk-forward folds / bootstrap blocks of [Sharpe or log-growth/(1+Ulcer)], MINUS penalties: trade count below N_min (hard reject), parameter-neighborhood standard deviation, and complexity penalty lambda*n_params.
- Neighborhood-smoothed objective: J_smooth(theta) = median of J over theta +/- 1 grid step in every dimension (3^d cube). Optimize J_smooth, not J.
- Pruning (Optuna MedianPruner) is for ML training curves; do not use on backtests unless fold-wise results are reported incrementally, and pruned trials still count in K.

### Gaps
- No empirical comparison of grid vs TPE for trading overfitting was found in fetched sources.

---

## A3. Plateaus vs peaks; nested walk-forward; re-optimization frequency

### Takeaway
Pick the center of a broad stable region, validate with nested/anchored walk-forward where the test segment is never used for selection, and re-optimize on a fixed schedule decided in advance.

### Cited Findings
- QuanterLab describes its walk-forward as tuning a rule on past years only and then judging on subsequent unseen years — [QuanterLab MCP description in this environment](https://quanterlab.com) (tool instructions; no stable article URL fetched).

### Inferences
- Plateau test procedure: (1) compute J on the full grid; (2) for each cell compute J_smooth as above and the neighborhood dispersion; (3) select the cell with max J_smooth subject to: >= 80% of neighbors have J >= 0.8*J_best_smooth and sign-consistent profit; (4) then shift every parameter +/-20% and confirm degradation < ~30%. A peak with neighbors collapsing is rejected.
- Walk-forward (Pardo): rolling or anchored IS window of length L_IS, OOS window L_OOS (typical L_IS:L_OOS between 3:1 and 5:1), step = L_OOS. Walk-forward efficiency WFE = annualized OOS return / annualized IS return; Pardo-style threshold > ~50-60% (practitioner rule). Stitch OOS segments into ONE equity curve and compute all headline metrics only on it.
- Nested: outer loop = walk-forward OOS (never touched); inner loop = parameter selection by CV inside the IS window (purged/embargoed K-fold or inner rolling folds, Lopez de Prado). Embargo >= max holding period + indicator lookback to prevent leakage.
- Re-optimization frequency: choose from the data's regime half-life, commonly every 3-12 months for daily strategies; fix the schedule in advance; the walk-forward OOS length equals the re-optimization period so the test mimics live behavior. Optimizing more often multiplies K and trading costs from parameter churn.
- Combinatorial purged CV (CPCV) and CSCV/PBO (Bailey et al.) give a distribution of OOS performance and Probability of Backtest Overfitting; PBO > 0.5 means the in-sample winner is usually below median OOS.

### Gaps
- Pardo's WFE threshold and window ratios not verified from his book this session.

---

## A4. Logging trials (K), multiple testing, validation hygiene, stopping

### Takeaway
Log every trial (params, fold results, per-trial return series if possible) so a Deflated Sharpe Ratio can be computed; never tune on the final OOS set; stop on a pre-registered trial budget or when the best deflated metric stops improving.

### Cited Findings
- DSR corrects for selection bias under multiple testing and non-normality (Bailey & Lopez de Prado, J. Portfolio Management 40(5), 2014) — [SSRN 2460551](https://papers.ssrn.com/abstract=2460551).
- The benchmark is E[max SR] over N unskilled trials, approximated as mu + sigma*[(1-gamma)*Phi^-1(1-1/N) + gamma*Phi^-1(1-1/(N*e))], gamma = Euler-Mascheroni (0.5772), sigma = std of SR across trials; many trials are not independent so effective N should be estimated, e.g. by clustering (Lopez de Prado 2018) — [search summary incl. endgame docs](https://endgame-ml.readthedocs.io/en/latest/_modules/endgame/utils/sharpe.html) (secondary; verify against paper).
- QuantStats PSR: PSR = Phi( SR_hat / se ), se = sqrt((1 - g1*SR + ((g2-1)/4)*SR^2)/(n-1)), per-period SR, g1 skew, g2 raw kurtosis — [quantstats stats.py](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- TradingCalc exposes a DSR workflow (workflow_run_dsr) and Sharpe-with-autocorrelation stats (workflow_run_sharpe_stats) usable as an independent check — [TradingCalc MCP tool list in this environment](https://plugin:tradingcalc:tradingcalc).

### Inferences
- Trial log schema (one row per trial, append-only, written BEFORE looking at results): trial_id, timestamp, sampler, seed, params, data window, fold scores, objective, n_trades, per-period return series hash. K = number of distinct parameter sets ever evaluated on that dataset, INCLUDING earlier sessions, discarded ideas, other indicators, other symbols/timeframes. Under-counting K is the commonest mistake.
- DSR recipe: SR0 = sqrt(V[SR_trials]) * [(1-gamma)*Phi^-1(1-1/K_eff) + gamma*Phi^-1(1-1/(K_eff*e))]; DSR = Phi( (SR_hat - SR0)*sqrt(T-1) / sqrt(1 - g1*SR_hat + ((g2-1)/4)*SR_hat^2) ), all SRs per-period (non-annualized), T = number of return observations. Accept only if DSR >= 0.95.
- Bonferroni/Holm for hypothesis-count style testing: alpha_adj = alpha/K; with K in hundreds nearly nothing survives, which is the point.
- OOS hygiene: split once into Train/Validation/Final-holdout. The holdout is evaluated once per strategy family; if the result prompts any change, the holdout is burned and a new unseen period (or paper-trade) is required. Walk-forward OOS segments used for selecting between strategies are no longer clean.
- Stopping: pre-register max K (e.g. 200-500); stop when the best J_smooth has not improved >1 SE over the last 25-30% of trials, or when K hits budget. Report K with every result.

### Gaps
- Wikipedia DSR page returned 404 and primary PDFs were not text-extractable; exact DSR constants rely on secondary summaries and memory.

---

## B1. Annualization by timeframe; sqrt(N) and autocorrelation (Lo 2002)

### Takeaway
Annualize Sharpe/vol by sqrt(periods per year) and returns by compounding the period return over periods per year, only when returns are IID-ish; with serial correlation use Lo's eta(q). Periods per year must match the data's real sampling, not a default 252.

### Cited Findings
- Empyrical defines Sharpe = mean(excess)/std(excess, ddof=1) * sqrt(ann_factor); annual vol = std(ddof=1)*ann_factor^(1/alpha) with alpha=2; factors monthly=12, weekly=52, daily=252 (constants imported from periods module) — [empyrical stats.py](https://raw.githubusercontent.com/quantopian/empyrical/master/empyrical/stats.py).
- QuantStats: Sharpe and volatility scale by sqrt(periods) with default 252; Sharpe subtracts rf de-annualized per period; "smart" variants divide by an autocorrelation penalty — [quantstats stats.py](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- Lo (FAJ 2002, 58(4):36-52) shows sqrt(12) scaling of monthly Sharpe is valid only under special conditions and the correct factor depends on serial correlation — [CFA Institute](https://rpc.cfainstitute.org/research/financial-analysts-journal/2002/the-statistics-of-sharpe-ratios); [Berkeley PDF copy](https://traders.studentorg.berkeley.edu/papers/The-Statistics-of-Sharpe-Ratios.pdf).
- Factor (secondary source, consistent with own derivation): eta(q) = q / sqrt( q + 2*sum_{k=1}^{q-1} (q-k)*rho_k ); equals sqrt(q) if all rho_k = 0; positive autocorrelation lowers it; SR_annual = eta(q)*SR_period — [metricgate summary](https://metricgate.com/docs/lo-autocorrelation-sharpe/). Note Benhamou's arXiv rendering of the same ratio looks different (sqrt(q/(1+2 sum (q-k) rho_k)), probably a typo/omitted factor) — [arXiv 1808.04233](https://arxiv.org/pdf/1808.04233).

### Inferences
- Periods per year N: daily equities/futures 252 (some use 260 or 365 for calendar-day returns; be consistent); weekly 52; monthly 12; quarterly 4; 24/7 crypto daily 365 (do NOT use 252); intraday equities N = bars_per_session * sessions_per_year (5-min US equities: 78*252 = 19,656; 1-hour: 6.5 -> 7 bars incl. partial open*252; US futures nearly 23h sessions: compute from actual bar counts); 24/7 crypto 1h: 24*365 = 8,760; 15m: 96*365 = 35,040. Best practice: N = (number of return observations)/(years elapsed from timestamps), then round, so gaps/holidays are handled empirically.
- Annualized return from period mean: arithmetic ann = mu*N; geometric ann = (prod(1+r))^(N/T) - 1 = CAGR. Annual vol = s*sqrt(N). Log returns: sum over time exact; annual log return = N*mean(log r).
- Lo practical recipe: estimate rho_1..rho_q on period excess returns (q up to ~ N, or limit to AR(1) with Newey-West style lag cap); in AR(1) case eta(q) = q / sqrt( q + 2*rho/(1-rho) * ( q - (1-rho^q)/(1-rho) ) )... verify by numeric sum rather than closed form. Overlapping multi-day holding returns and smoothed/illiquid marks inflate rho and make naive sqrt(N) too high; mean-reverting (negative rho) series makes it too low.
- Intraday-bar Sharpe via sqrt(19,656) magnifies noise; compute daily P&L (resample to daily returns incl. zero days) and annualize with 252/365.

### Gaps
- Lo's own equations were not text-extracted (PDF compressed); eta(q) taken from a secondary source plus an independent check.

---

## B2. Exact definitions of performance metrics

### Takeaway
Fix conventions explicitly (return type, ddof, rf, target, denominator). Use the formulas below; QuantStats and empyrical differ in small ways that the verifier must expect.

### Cited Findings
- Sharpe (both libs): mean(excess)/std(excess, ddof=1)*sqrt(N); rf per period = rf_annual de-annualized — [empyrical](https://raw.githubusercontent.com/quantopian/empyrical/master/empyrical/stats.py), [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- Sortino, QuantStats: downside = sqrt( sum(min(x,0)^2) / count(ALL obs) ), Sortino = mean(excess)/downside * sqrt(N) — full-sample denominator, target applied via excess — [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- Sortino, empyrical: annual mean (mean*N) divided by downside_risk = sqrt(mean(min(r - target,0)^2)) * sqrt(N); mean over all obs (full sample), required_return is subtracted — [empyrical](https://raw.githubusercontent.com/quantopian/empyrical/master/empyrical/stats.py). Both equal mean/DD * sqrt(N).
- CAGR (QuantStats): (prod(1+r))^(1/years) - 1, years = count/periods; rf not applied; non-compounded option uses sum(r) — [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py). Empyrical annual_return = ending_value^(1/num_years) - 1, num_years = len/ann_factor.
- Max drawdown: prepend starting value, wealth/cummax(wealth) - 1, take min (negative number) — both libs. Calmar = CAGR / |MaxDD| (empyrical returns NaN if MaxDD is not negative).
- Ulcer index (QuantStats): sqrt( sum(dd^2)/(n-1) ), dd = wealth/cummax - 1 (many references use divisor n; QuantStats uses n-1) — [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- Profit factor (QuantStats): sum(r>=0)/|sum(r<0)|; zeros counted as wins; 0 if no wins and no losses, inf if no losses — [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- Omega (empyrical): sum of (r - rf - threshold)^+ divided by sum of (.)^-, threshold converted from annual: (1+req)^(1/N) - 1 — [empyrical](https://raw.githubusercontent.com/quantopian/empyrical/master/empyrical/stats.py).

### Inferences
Trade-list metrics (T trades, pnl_i in currency or %, W wins, L losses):
- Win rate p = W/T. Avg win = mean(pnl | pnl>0); avg loss = mean(|pnl|) | pnl<0. Payoff ratio b = avg_win/avg_loss.
- Expectancy per trade E = p*avg_win - (1-p)*avg_loss = mean(pnl); in R-multiples E_R = mean(pnl_i/risk_i). Identity check: E = (profit_factor-based) ... PF = (p*avg_win)/((1-p)*avg_loss) = p*b/(1-p). Verifier must confirm PF = gross profit/gross loss = p*b/(1-p) exactly.
- Breakeven win rate p* = 1/(1+b).
- Net profit = sum(pnl) after commissions/slippage; gross vs net must be labeled.
- Recovery factor = net profit / |max DD in currency| (same units; can also be total return / |MaxDD%|).
- MAR ratio = CAGR since inception / |MaxDD| (same as Calmar with whole history; Calmar traditionally uses trailing 36 months). 
- Sharpe: arithmetic: SR = (mean(r_t) - rf_t)/std(r_t); log-return version: use log r for std but differences from arithmetic are small only at low vol; do not mix (mean of log returns = geometric mean approx mu - s^2/2, so log-based Sharpe is biased low by about s/2 per period relative to arithmetic).
- Sortino with target tau: DD = sqrt( (1/n) * sum_{t} min(r_t - tau, 0)^2 ), n = ALL periods (not just negative ones); Sortino = (mean(r) - tau)/DD. Bacon: "downside deviation" uses full sample; the common error is dividing by number of negative obs.
- Max DD from equity E_t: DD_t = E_t/max_{s<=t}E_s - 1; MaxDD = min_t DD_t (percent). Dollar drawdown = max(peak - E_t). Compute on mark-to-market equity, not on closed-trade equity, else MaxDD is understated.
- Ulcer = sqrt(mean(DD_t^2)) with DD in percent; UPI (Martin ratio) = (CAGR - rf)/Ulcer.
- Percent drawdown of an equity curve that can go below peak by more than 100% (futures in dollars without a base) is meaningless; fix initial capital.

### Gaps
- Bacon's book and Sortino & Price paper were not fetched; Sortino convention is confirmed only via library source.

---

## B3. Kelly criterion

### Takeaway
Discrete: f* = p - q/b. Continuous/Gaussian: f* = (mu - r)/sigma^2 = SR/sigma. Use fractional Kelly (0.25-0.5) because estimates are noisy.

### Cited Findings
- Discrete: f* = p/l - q/g (l = fractional loss, g = fractional gain); with l=1, g=b: f* = p - q/b; even money f* = 2p-1; f can exceed 1 when the loss fraction is small — [Wikipedia Kelly criterion](https://en.wikipedia.org/wiki/Kelly_criterion).
- Growth: u(f) = p*ln(1+f*g) + q*ln(1-f*l); geometric growth r = (1+fg)^p (1-fl)^q — same page.
- Continuous (Thorp): f* = (mu - r)/sigma^2; approx growth G(f) ~ f*mu - (f*sigma)^2/2 + (1-f)r; Sharpe = (mu-r)/sigma so f* = SR/sigma; multi-asset u* ~ Sigma^-1 (mu - r) — same page. Example: 6% excess, 15% vol -> SR 0.4, Kelly 267% — same page.
- Fractional Kelly reduces volatility, drawdown and ruin risk and guards against estimation error at the cost of slower growth; overbetting beyond Kelly raises ruin risk — same page.
- QuantStats docstring uses f* = p - q/b with b = avg_win/|avg_loss| — [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py). TradingCalc has a Kelly drawdown frontier workflow (workflow_run_kelly_frontier).

### Inferences
- Max growth g(f*) for Gaussian = (mu-r)^2/(2 sigma^2) + r = SR^2/2 + r. Growth at fraction c*f* is g = (c - c^2/2)*SR^2 (excess): half Kelly gets 75% of max growth with 50% of the volatility; at c=2 growth is 0.
- Estimation error: with SR estimated over Y years, shrink f toward 0; practical c = 0.25-0.5. Use LOWER confidence bound on edge, not the point estimate.
- Trade-based Kelly requires i.i.d. trades and a fixed stake definition; f is a fraction of risked capital only when loss per unit stake = 1 (use f*=p/l - q/g otherwise).
- Mistake: applying Kelly with the in-sample optimized edge (inflated by selection) — deflate SR first (A4).

### Gaps
- Specific half-Kelly growth/variance figures were not on the fetched page; the (c - c^2/2) result is derived, not cited.

---

## B4. Common computation errors in backtest reports

### Takeaway
Most discrepancies come from mismatched N, per-trade vs per-period Sharpe, dropping flat days, using dollars vs percent, and rf handling.

### Cited Findings
- rf: QuantStats subtracts rf in Sharpe/Sortino but NOT in CAGR/Calmar; PSR uses len(r) including NaNs while other stats use count (gaps change results); Sharpe errors if rf nonzero and periods is None — [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py).
- QuantStats counts zero returns as wins in profit factor; max drawdown prepends the initial point — same source.
- Naive sqrt(N) annualization is only valid under IID returns (Lo 2002), see B1.

### Inferences
- Per-trade Sharpe: mean(trade_ret)/std(trade_ret)*sqrt(trades per year) is NOT a time-based Sharpe; it ignores time between trades/flat periods and is inflated by selecting trade count. Correct: build a per-period (daily) return series including flat days at zero (or cash rf), then annualize with N. Dropping zero-return days raises mean and shrinks std inconsistently, overstating Sharpe when the strategy is often flat.
- Compounding vs not: if position size is a fixed notional, sum of returns/pnl is right and CAGR from compounding is wrong; if reinvesting, use geometric. Do not take compounded CAGR with fixed-size dollar P&L.
- Futures: P&L in dollars (tick value * contracts); returns must be pnl_t / equity_{t-1} with a stated starting capital; percent-of-price returns on a contract ignore leverage and margin and are not strategy returns. Roll gaps: use back-adjusted series with consistent adjustment type (difference-adjusted for dollars, ratio-adjusted for returns).
- Using trade return on notional while capital is only partially deployed understates risk-adjusted capital use; use returns on total equity.
- std ddof: sample (n-1) vs population; with n large negligible, with small samples biases ~ 1/(2n).
- Annualizing vol of log vs simple returns, mixing arithmetic mean * N with geometric CAGR in the same ratio (e.g., "Sharpe" numerator CAGR) is wrong.
- Calmar/MAR period mismatch: 3-year Calmar vs full-history.
- Look-ahead bias, using adjusted-close/exit on same bar, and costs omitted are not math errors but invalidate metrics; verifier should flag if gross == net.
- Time zone/session handling for intraday: bar counts per day vary (half days); derive N empirically.
- Win rate/expectancy with scaled exits: count a "trade" as one round-trip position, not each fill.
- Profit factor > 3 or Sharpe > 3 on daily data with > 100 trades is a red flag for leakage/overfit.

### Gaps
- No single published catalog of errors fetched; list synthesized from library code behavior and practitioner knowledge.

---

## B5. Numerical verification procedure and sanity bounds

### Takeaway
Recompute every headline metric independently from the raw trade list and equity curve, using identities and bounds; cross-check with TradingCalc and a reference library; tolerate only documented convention differences.

### Cited Findings
- TradingCalc offers signed, reproducible tools including system_verify, workflow_run_sharpe_stats (autocorrelation-corrected Sharpe), workflow_run_dsr, workflow_run_cagr, workflow_run_var_cvar, workflow_run_portfolio_tearsheet, workflow_run_kelly_frontier — [TradingCalc MCP server instructions in this environment](https://plugin:tradingcalc:tradingcalc).
- Reference implementations for cross-check: [quantstats](https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py), [empyrical](https://raw.githubusercontent.com/quantopian/empyrical/master/empyrical/stats.py).

### Inferences
Verifier checklist:
1. Reconstruct equity: E_T = E_0 + sum(pnl_i) (non-compounded) and compare to reported end equity within rounding; reconcile gross - costs = net.
2. Counts: W + L + B(breakeven) = T; win rate = W/T.
3. Identities: avg_win*W - avg_loss*L = net profit (net of costs); PF = gross profit/gross loss = p*b/(1-p); expectancy = net/T.
4. Build daily return series r_t = (E_t - E_{t-1})/E_{t-1} from mark-to-market equity including flat days; compute Sharpe = mean/std(ddof=1)*sqrt(N) with N from timestamps; compare reported value; difference tolerance ~1e-6 for same conventions.
5. CAGR = (E_T/E_0)^(1/years) - 1 with years from calendar dates (days/365.25); cross-check with N-based years.
6. MaxDD via cummax recomputation; verify MaxDD <= 0 and |MaxDD| <= 100% for unlevered; Calmar = CAGR/|MaxDD|; Recovery factor = net profit/|DD$|.
7. Sanity bounds: |Sharpe_daily| per-period <= ~0.3 typical (annual SR ~4.8 at 252); annual SR > 3 for a non-HFT strategy -> suspicious; Sortino >= Sharpe when returns are not heavily left-skewed; SR <= sqrt(T)-ish bound: t-stat = SR_period*sqrt(T); Kelly f* from p,b must be in [0,1] for no leverage; CAGR vs mean*N: geometric <= arithmetic, difference ~ sigma^2/2 per year; Ulcer <= |MaxDD|; MaxDD sign consistent with total return; PF > 1 iff net profit > 0 (gross-based) and expectancy > 0.
8. Autocorrelation check: compute rho_1..rho_k; if |rho_1| > 0.1 or series smoothed/overlapping, report Lo-adjusted Sharpe = eta(N)*SR_period alongside the naive one.
9. Deflation: given K and the per-period SR distribution across trials, compute PSR and DSR (A4) and report DSR; flag if DSR < 0.95.
10. Reproducibility: re-run with same seed/data hash; report library version and conventions (ddof, rf, N, target, return type).
11. Convention tolerance table: QuantStats vs empyrical Sortino match; Ulcer divisor n-1 vs n differs by factor sqrt((n-1)/n); QuantStats profit factor counts zeros as wins; empyrical Calmar uses its annual_return.

### Gaps
- Bound "annual SR > 3 suspicious" is a practitioner heuristic, not from a fetched source.

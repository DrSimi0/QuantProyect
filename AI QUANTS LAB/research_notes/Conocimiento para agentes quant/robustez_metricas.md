# Robustness and Statistical-Confidence Metrics for Systematic Trading Strategies

Provenance legend. [V] = verified this session against fetched text. [K] = standard formula from the cited primary paper, written from knowledge and not re-read this session (math glyphs were lost in PDF text extraction). [H] = practitioner heuristic, not from a primary source; treat as tunable defaults. Notation: SR = non-annualised Sharpe on the sampling frequency of returns; T = number of return observations; g3 = skewness; g4 = (non-excess) kurtosis (normal = 3); Phi = standard normal CDF; Phi^-1 = its inverse; gamma = 0.5772156649 (Euler-Mascheroni).

## Walk-Forward Analysis (anchored vs rolling, window sizing, WFE, multi-period matrix)

### Takeaway
WFA optimises on an in-sample (IS) window, trades the next out-of-sample (OOS) window with frozen parameters, then slides forward; the stitched OOS segments are the only honest equity curve. The common acceptance rule is WFE >= 50%, but definitions differ between sources (annualised-return ratio vs Sharpe ratio vs mean ratio), so the agent must fix one definition and report it.

### Cited Findings
- TradeStation treats Walk-Forward Efficiency >= 50% as a rule of thumb for a successful WFA, computed by comparing annualised rate of return IS vs OOS — [TradeStation WFO help](https://help.tradestation.com/09_01/tswfo/topics/walk-forward_summary_out-of-sample.htm)
- Secondary sources attribute the >50% minimum to Pardo; other definitions in circulation: total OOS mean / preceding IS mean, and OOS Sharpe / IS Sharpe. A commercial blog gives bands (50-70% acceptable etc.) and an extra filter of OOS-window win rate > 60%, but these are NOT confirmed from Pardo's book — [Backtrex WFE thresholds](https://backtrex.com/en/blog/walk-forward-efficiency-ratio-thresholds)
- General description of walk-forward optimisation (rolling vs anchored, re-optimise per window) — [Wikipedia: Walk forward optimization](https://en.wikipedia.org/wiki/Walk_forward_optimization)
- Pardo's book, The Evaluation and Optimization of Trading Strategies (2nd ed., Wiley 2008), is the primary source for WFE and the walk-forward matrix; not retrievable here — [index copy](https://typeset.io/pdf/the-evaluation-and-optimization-of-trading-strategies-1v4948xmy2.pdf)

### Inferences (working spec for the toolkit; [H] unless noted)
- Definitions:
  - Anchored: IS start fixed, IS grows each step; OOS window of fixed length. Use for slow-adapting/low-frequency strategies and when data is scarce. Rolling: fixed-length IS slides; use for regime-adaptive strategies.
  - WFE_ann = [annualised OOS return (stitched)] / [annualised IS return (mean of optimised IS windows)]. Also compute WFE_SR = SR_OOS / SR_IS (preferred; scale-free). If IS return <= 0, WFE is undefined: return NaN and flag FAIL.
  - Window sizing: OOS length = 15-35% of IS length (Pardo suggests roughly 10-30%, [H]); IS must contain enough trades per window (>= 30, ideally >= 100 across all OOS); >= 8-10 walk-forward steps; total OOS trades >= 100. Optimisation grid should be coarse (parameter combos << IS trades).
  - Run-time re-optimisation interval = OOS window length.
- Metrics to report: WFE (both), % of OOS windows profitable, OOS profit factor, OOS max DD vs IS max DD, parameter drift (std of chosen parameter / range across windows), stitched OOS equity curve, OOS trade count.
- Thresholds [H]: WFE >= 0.50 minimum pass; 0.50-0.70 acceptable; > 0.70 good; > 1.0 suspicious (check for IS windows that were unusually bad, or look-ahead). Profitable OOS windows >= 60-70%. Stitched OOS must be net-profitable after costs. Parameter drift low: chosen parameters should stay within the same plateau.
- Multi-period WF matrix: run WFA over a grid of (IS length, OOS length) pairs (e.g., IS in {2,3,4,5}y x OOS in {3,6,12}m); fill a matrix with WFE / OOS Sharpe. Robust = most cells pass (>= 70% of cells with WFE >= 0.5) and no single cell drives the result. Report the min, median and IQR of the matrix; verdict uses the median and the pass fraction, not the max.
- Always keep a final untouched holdout beyond the last WFA window; WFA parameter-grid and window choices are themselves trials (count them in DSR).

### Gaps
- No primary-source confirmation of Pardo's exact thresholds and window-ratio guidance (book is paywalled); the 50% figure is only confirmed via TradeStation and secondary sources.

## Monte Carlo methods

### Takeaway
Use several distinct MC families, each answering a different question: trade-order reshuffle (path/drawdown risk, not edge), bootstrap with replacement (sampling uncertainty of Sharpe/CAGR), block bootstrap (autocorrelation), permutation/randomised entry tests (is the edge distinguishable from luck), and price-noise / parameter-jitter tests (fragility). Report distributions and percentiles, not single numbers.

### Cited Findings
- Stationary bootstrap is the resampling scheme used in White's Reality Check and Hansen's SPA; Romano-Wolf argue studentisation should be done inside each bootstrap sample — [Sheppard AFE Week 4 handout](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/AFE_Week_4_handout.pdf); [Sheppard AFE Week 5 markup](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/AFE_Week_5_markup.pdf)
- Masters' monograph (Permutation and Randomization Tests for Trading System Development) and Aronson's Evidence-Based Technical Analysis are the standard sources for permutation / randomised-entry tests; not retrieved this session.

### Inferences (specs; [K]/[H])
- (a) Trade-order shuffle (without replacement): permute the N trade P&Ls (as % of equity at entry, or fixed-fractional) M >= 5,000 times. Total return and trade-set Sharpe are invariant; only max drawdown, time underwater, longest losing streak, ending-equity path vary. Report DD percentiles (50/75/90/95/99), compare backtest DD to the distribution (backtest DD below the 50th percentile = lucky ordering). Use 95th/99th percentile DD for position-size and capital planning.
- (b) Trade bootstrap (with replacement): draw N trades with replacement. Gives CI for total return, CAGR, Sharpe, profit factor, expectancy. CI = percentile [2.5, 97.5] (or BCa). Fail flag if lower 5th-percentile expectancy <= 0 or P(CAGR<0) > 5-10%.
- (c) Block bootstrap for autocorrelated returns/trades: moving-block (fixed length b) or stationary bootstrap (geometric block length, mean b; Politis-Romano 1994). Rule of thumb b ~ T^(1/3) (e.g., 252 daily obs -> ~6); or choose b via Politis-White (2004) automatic selection (arch.bootstrap.optimal_block_length in Python `arch`). Use on daily return series; for trade lists use blocks when streakiness exists (Ljung-Box / runs test p < 0.05).
- (d) Permutation / randomised-entry tests (Masters/Aronson):
  - Position-permutation (Masters): keep the market return series, randomly permute (or circularly shift) the strategy's position vector; compute statistic (mean return or SR) per permutation; p = (1 + #{stat_perm >= stat_obs}) / (1 + M). Tests timing skill while preserving exposure profile/long-short bias.
  - Return-permutation (bar-shuffle) is used for the "is IS optimum better than best-of-random-optimisations" test: permute price changes (breaking serial structure), re-run the FULL optimisation each time, and compare the real best objective with the distribution of best-of-optimisation objectives (this handles selection bias, Masters' in-sample-overfitting test). M >= 1,000 (costly).
  - Randomised entry: same number of trades and holding periods/exits as the strategy but random entry dates; the strategy's metric must exceed the 95th percentile of the random distribution (p < 0.05).
  - Detrend / demean the market series first (Aronson) so a drift-bearing benchmark is not credited as skill.
- (e) Noise injection on prices: multiply each OHLC bar by exp(eps), eps ~ N(0, (k * sigma_bar)^2) with k in {0.05, 0.1, 0.25}; or shift each bar's O/H/L/C by a random fraction of ATR; or drop/replace 5-10% of bars; add random slippage ~ U(0, 2x assumed cost). Pass if median Sharpe retains >= 70% of baseline at k=0.1 and the 5th-percentile Sharpe > 0.
- (f) Parameter jitter: for each of M runs, perturb all parameters by +-10-20% (uniform or Gaussian, relative) and re-backtest without re-optimising; report distribution of Sharpe/CAGR/MaxDD; pass if >= 80% of runs are profitable and median Sharpe >= 70-75% of baseline.
- (g) Statistics to report: percentiles (5/25/50/75/95) of CAGR, Sharpe, MaxDD, Calmar; P(MaxDD > X) for user's limit X; probability of ruin = fraction of simulated paths whose equity drops below ruin level (e.g., -50% or account stop-out) at any time within horizon; P(loss over horizon); median time-to-recover; CI of Sharpe via bootstrap and analytic (PSR-style) SE as cross-check; expected shortfall of terminal wealth.
- Always simulate trade P&L in the same sizing regime as live (fixed fractional vs fixed lots changes the DD distribution a lot); include costs; M >= 5,000 (>= 10,000 for tail percentiles).

### Gaps
- Specific Masters/Aronson procedures are summarised from general knowledge; primary books not retrieved. The k-multipliers, retention thresholds (70%, 80%) are practitioner heuristics without a single citable source.

## Parameter sensitivity (plateau vs peak)

### Takeaway
A robust strategy sits on a broad plateau of the parameter surface; an isolated sharp peak is a hallmark of curve-fitting. Evaluate neighbours, not the optimum.

### Cited Findings
- Backtest-overfitting literature frames optimisation over a parameter grid as N trials, selection of the IS-best as the overfit mechanism — [Bailey et al., PBO](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) [V]

### Inferences (specs; [H])
- Neighbourhood metric: for the chosen parameter vector p* on a grid, take all neighbours within +-1 step (and also +-2 steps) in every dimension. Compute: neighbour median of objective (Sharpe or Calmar) / objective(p*) = neighbourhood ratio; fraction of neighbours with objective > 0; fraction retaining >= 70% of objective(p*).
- Thresholds: neighbourhood-median ratio >= 0.80 (+-1 step) robust; 0.60-0.80 borderline; < 0.60 fragile (peak). >= 80% of neighbours profitable, worst neighbour retains >= 50%. Single-parameter degradation: moving a parameter by +-10-20% should reduce Sharpe by < 20-30%.
- Plateau area: share of the full grid with objective >= 80% of the max (a plateau fraction > 10-15% of the grid suggests structure); smoothness via mean absolute gradient / Laplacian of the surface; apply a Gaussian-smoothed surface and pick argmax of the smoothed surface instead of raw argmax (stability-based selection).
- Heatmaps: 2-D slices of Sharpe/Calmar/PF over parameter pairs (others at chosen value); also heatmap of trade count to flag cells with too few trades (< 30 -> mask). Check that the optimum is not on the grid edge (edge optimum = range too narrow or trend in parameter).
- Cross-asset/timeframe sensitivity: same parameters on correlated instruments/timeframes should be positive-expectancy in >= 60-70% of cases.
- Count grid size in the trial count for DSR/PBO.

### Gaps
- No single primary source for the numeric thresholds; they are community heuristics and should be configurable.

## Probabilistic Sharpe Ratio (PSR) and Minimum Track Record Length (MinTRL)

### Takeaway
PSR is the probability that the true Sharpe exceeds a benchmark SR*, given estimation error inflated by negative skew and fat tails. MinTRL is the number of observations needed for PSR to reach a confidence level.

### Cited Findings
- PSR and MinTRL were introduced in Bailey & López de Prado, "The Sharpe Ratio Efficient Frontier" (J. of Risk 15(2), 2012); the DSR paper reuses PSR as its base statistic — [Bailey & López de Prado, DSR (2014)](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) [V that DSR builds on PSR/MinTRL; formula glyphs not recoverable from text extraction]
- Under the usual Mertens (2002) result, the asymptotic variance of the SR estimator for non-normal IID returns is (1 - g3*SR + (g4-1)/4 * SR^2)/(T-1) — [K], same references.
- Open-source cross-checks: mlfinlab, pypbo, and the TradingCalc `workflow_run_dsr` / `workflow_run_sharpe_stats` tools can be used to validate numbers (not independently run here).

### Inferences (exact formulas; [K])
- SR_hat = (mean(r) - rf) / std(r) (non-annualised, per-period). Annualise by sqrt(periods_per_year) only for display; PSR, DSR and MinTRL use per-period SR with T in the same periods.
- PSR(SR*) = Phi( (SR_hat - SR*) * sqrt(T - 1) / sqrt( 1 - g3 * SR_hat + ((g4 - 1)/4) * SR_hat^2 ) )
  - g3 = sample skewness, g4 = sample (non-excess) kurtosis. With normal returns (g3=0, g4=3) denominator = sqrt(1 + SR_hat^2/2).
  - Pass PSR(0) >= 0.95 (one-sided 5%); SR* often set to 0, or to the benchmark/hurdle (per-period).
- MinTRL (in observations) = 1 + [ 1 - g3*SR_hat + ((g4-1)/4)*SR_hat^2 ] * ( Phi^-1(1 - alpha) / (SR_hat - SR*) )^2 , for confidence 1 - alpha (e.g., 0.95 -> z = 1.645). Requires SR_hat > SR*; else infinite. Compare with actual T: track record is sufficient iff T >= MinTRL. Convert to years: MinTRL / periods_per_year.
- Implementation notes: use per-period SR for both SR_hat and SR*; use the sample moments from the same series (unbiased skew/kurt optional); if returns are autocorrelated, correct SR scale (Lo 2002: annualisation factor eta(q) = q / sqrt(q + 2*sum_{k=1}^{q-1}(q-k) rho_k)) or use block-bootstrap CI as cross-check; PSR is not valid for strategies with a very small number of trades (< 30) — use trade-level bootstrap instead.
- Practical thresholds [H]: PSR(0) > 0.95 = statistically significant skill; 0.90-0.95 borderline; < 0.90 insufficient. MinTRL <= actual T required; flag if MinTRL > 1.5x available history as INCONCLUSIVE.

### Gaps
- Formulas could not be re-read from the PDF because Greek/math glyphs were stripped by text extraction; they match the standard published form and the Mertens variance, but should be cross-checked numerically against mlfinlab/pypbo/TradingCalc before relying on them.

## Deflated Sharpe Ratio (DSR)

### Takeaway
DSR = PSR evaluated at a benchmark SR0 equal to the expected maximum Sharpe among K trials under the null of zero true skill, so it corrects for selection bias from multiple testing (plus non-normality and short samples).

### Cited Findings
- Expected maximum of N independent trial Sharpes ~ N(E[SR], V[SR]) is approximated using the Euler-Mascheroni constant gamma (~0.5772) and the Gaussian CDF; Appendix 1 of the paper proves it — [Bailey & López de Prado (2014)](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) [V: text confirms the structure "E[max] = E[SR] + sqrt(V[SR]) * ((1-gamma) Phi^-1[1-1/N] + gamma Phi^-1[1-1/(N e)])"; the glyph-stripped equation (1) matches]
- When trials are not independent, N is replaced by an effective number of independent trials from the average correlation rho_hat: N_hat = rho_hat + (1 - rho_hat) * N (Eq. 9, interpolating between rho=1 -> 1 trial and rho=0 -> N trials); the paper warns that average correlation is limited and may itself be overfit, and suggests dimension reduction / clustering (Bailey & López de Prado 2012b) or information-theoretic redundancy measures — [same paper, Appendix 3](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) [V]
- The paper uses SR0 = E[max{SR_n}] as the rejection threshold, though DSR could be computed on a different threshold — [same paper](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) [V]

### Inferences (exact formulas; [K] verified structurally above)
- SR0 = sqrt(V[{SR_k}]) * ( (1 - gamma) * Phi^-1(1 - 1/N) + gamma * Phi^-1(1 - 1/(N*e)) ), with E[SR_k] = 0 under the null (otherwise add E[SR_k]).
  - V[{SR_k}] = cross-sectional variance of the K trial Sharpes (per-period units, same units as SR_hat). If trial Sharpes are unavailable, plug in the analytic estimate V ~ (1 - g3*SR + (g4-1)/4*SR^2)/(T-1) (variance of a single estimator under the null), a conservative/less-informative proxy [H].
  - N = number of independent trials; use N_hat = rho_hat + (1 - rho_hat) * N, or cluster trial return series (e.g., hierarchical clustering on correlation distance sqrt((1-rho)/2), take number of clusters, per López de Prado's ONC method) to get effective N [K/H].
- DSR = PSR(SR0) = Phi( (SR_hat - SR0) * sqrt(T - 1) / sqrt( 1 - g3*SR_hat + ((g4-1)/4)*SR_hat^2 ) ), where SR_hat is the selected (best) strategy's Sharpe, and g3, g4, T come from its own return series.
- Interpretation [H]: DSR >= 0.95 = survives multiple-testing at ~5% level; 0.90-0.95 marginal; < 0.50 = indistinguishable from the best of K lucky draws. DSR is a probability (not a Sharpe); some libraries report the deflated SR value itself (SR_hat - SR0) — disambiguate.
- What counts as a trial: every distinct strategy configuration whose result influenced the final choice (parameter grid points, indicator variants, assets tried, timeframes, WFA window configs, discarded ideas). Under-counting trials is the common failure; log trials in a registry.
- Implementation: use per-period SRs consistently; SR0 grows slowly (like sqrt(2 ln N)): e.g., with V=1 (unit variance of SR estimates) N=10 -> ~1.57, N=100 -> ~2.5, N=1000 -> ~3.2 [approximate, computed from the formula; verify numerically].
- Reference implementations for cross-checking: mlfinlab (`deflated_sharpe_ratio`, `expected_max_sharpe`), TradingCalc `workflow_run_dsr`.

### Gaps
- Appendix numeric examples not extracted; the 0.95 threshold is convention, not stated as a rule by the authors in retrievable text.

## Probability of Backtest Overfitting (PBO) via CSCV

### Takeaway
CSCV splits the T x N matrix of strategy returns into S blocks, forms all C(S, S/2) train/test splits, picks the IS-best strategy in each, and records its OOS relative rank; PBO is the fraction of splits where that strategy ranks at or below the OOS median (logit <= 0).

### Cited Findings
- Algorithm [V]: (1) Build matrix M of order T x N (synchronous observations across N trials, performance metric computable on sub-samples); (2) partition rows into an even number S of disjoint submatrices M_s of order (T/S) x N; (3) form all combinations of S/2 submatrices — count C(S, S/2) (S=16 gives 12,870 — note the paper's text prints "12,780" but C(16,8) = 12,870); (4) for each combination c: (a) training set J = join of the S/2 submatrices in original order (T/2 x N); (b) testing set = complement; (c) compute performance vector R^c over N strategies on the train set and rank r^c; (d) same OOS -> R-bar^c and rank r-bar^c; (e) n* = best IS strategy; (f) relative OOS rank omega-bar_c = r-bar^c_{n*} / (N + 1) in (0,1); (g) logit lambda_c = ln( omega-bar_c / (1 - omega-bar_c) ); (5) distribution f(lambda) = share of combinations with each logit — [Bailey, Borwein, López de Prado, Zhu, PBO](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)
- High logits mean IS/OOS consistency (low overfitting); logit centred on positive values with left tail barely covering negative values gives PBO ~ 0; random/informationless backtest gives logit distribution centred at 0 — [same](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) [V]
- Paper recommends S = 16 (12,870 splits, SE of PBO estimate < 0.0045 per authors; quarterly blocks preserve serial-correlation structure); N must be >> 10 for a non-discrete logit distribution; example outputs: PBO 74% (overfit) vs 0.04% and 13% for other strategy sets — [same](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) [V]

### Inferences (formulas and thresholds)
- PBO = P[lambda <= 0] = integral_{-inf}^{0} f(lambda) dlambda = (1/#C) * sum_c 1{lambda_c <= 0} [K; definition from paper].
- Companion outputs [K, from the same paper]: performance degradation (regression slope of OOS metric on IS metric for the selected strategies: slope < 0 or strongly < 1 = degradation); probability of loss P[R-bar_{n*} < 0]; stochastic dominance of the OOS distribution of selected strategy over the average strategy (first/second order).
- Interpretation [H]: PBO < 0.10 low risk; 0.10-0.30 moderate; 0.30-0.50 high; >= 0.50 = selection no better than chance (reject). Many practitioners (and the verdict below) use PBO < 0.20-0.25 as pass.
- Requirements: include ALL tried configurations as columns (including poor ones), otherwise PBO is understated; metric must be computable per block (Sharpe is fine; drawdown depends on order); aligned timestamps; blocks must exceed ~30-60 observations; T/S per block should be large enough for the metric.
- Implementation: itertools.combinations(range(S), S//2); for speed, precompute per-block sums/sums-of-squares to get Sharpe on any union of blocks vectorised; use ties-aware ranking (average rank).
- Open-source cross-check: `pypbo` (esvhd) implements pbo() and psr/dsr helpers; mlfinlab has CSCV in its backtest-statistics module [not re-verified].

### Gaps
- Exact paper wording on PBO tiers not given; thresholds are conventions.

## Multiple-testing / data-snooping tests (White RC, Hansen SPA, Romano-Wolf, Holm) and OOS degradation

### Takeaway
RC/SPA test whether the best of many strategies beats a benchmark after accounting for snooping; Romano-Wolf StepM identifies all strategies that beat the benchmark with familywise error control; Holm/Bonferroni are simple, conservative corrections for p-value lists.

### Cited Findings
- White (2000) Bootstrap Reality Check tests whether the best model in-sample beats a benchmark after data snooping; Hansen (2005) SPA is more powerful and less sensitive to poor/irrelevant alternatives, uses studentised statistic and stationary bootstrap; Romano & Wolf (2005) stepwise (StepM) extends RC to detect further outperformers with FWE control and studentises within each bootstrap sample; Song (2012) hybrid test claimed power gains but a later paper shows size-control problems — [Sheppard AFE handouts](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/AFE_Week_4_handout.pdf); [arXiv 2008.02318](https://arxiv.org/pdf/2008.02318); [Romano-Wolf 2005 Econometrica 73(4):1237-1282 via search result](https://econ-papers.upf.edu/papers/712.pdf)
- Hansen (2005), JBES, DOI 10.1198/073500105000000063 (as cited in the search results).

### Inferences (formulas; [K])
- Setup: benchmark loss/return series; for strategy k, d_{k,t} = r_{k,t} - r_{bench,t}; dbar_k = mean_t d_{k,t}; k = 1..K.
- White RC: V_RC = max_k sqrt(T) * dbar_k (max of non-studentised stats, floored at 0 by including benchmark 0). Bootstrap (stationary, mean block length b ~ 10-20 daily): d*_{k,b} resampled, centred: Vstar_b = max_k sqrt(T) * (dbar*_{k,b} - dbar_k). p_RC = (1/B) sum_b 1{Vstar_b >= V_RC}. B >= 2,000-10,000.
- Hansen SPA: T_SPA = max( max_k sqrt(T) * dbar_k / omega_hat_k , 0 ), omega_hat_k^2 = bootstrap variance of sqrt(T)*dbar_k. Recentre: replace the centring by mu_hat_k^c = dbar_k * 1{ dbar_k >= -sqrt( (omega_hat_k^2 / T) * 2 ln ln T ) } (upper-recentred: "consistent" version), so poor strategies are not counted into the null distribution. p-values reported as lower/consistent/upper; use consistent.
- Romano-Wolf StepM: sort studentised stats t_k descending; step 1 compute critical value c_1 = (1-alpha) quantile of max_k (t*_k - t_k) over bootstrap; reject all k with t_k > c_1; remove rejected, recompute c over remaining, repeat until no further rejections. Controls FWER at alpha. Python: `arch.bootstrap.SPA`, `arch.bootstrap.StepM` (bootstrap-based, from the `arch` package; not re-verified here).
- Holm (step-down): sort p-values p_(1) <= ... <= p_(m); reject H_(i) iff p_(j) <= alpha/(m - j + 1) for all j <= i. Bonferroni: p_k <= alpha/m. Benjamini-Hochberg (FDR): largest i with p_(i) <= i*alpha/m [K].
- Pass criterion [H]: RC/SPA p < 0.05 (consistent SPA) for the strategy universe actually searched; with a list of strategies use Holm- or RW-adjusted p < 0.05.
- Out-of-sample degradation ratio: DegRatio = Metric_OOS / Metric_IS (Sharpe, annualised return, profit factor). Use the first OOS block (or stitched WFA). Heuristic [H]: >= 0.70 good; 0.50-0.70 acceptable; < 0.50 fragile; < 0 failed. Related: PBO "performance degradation" slope; also "OOS MaxDD / IS MaxDD" <= 1.5.
- Stability across subperiods/regimes [H]: split into >= 4-5 equal-length subperiods (or calendar years) and regimes (vol terciles via rolling vol or VIX, trend/range via ADX or SMA slope, bull/bear by 200d MA, rate regime). Metrics: % subperiods with positive return/Sharpe >= 70-80%; worst-subperiod Sharpe > -0.5 (or loss <= 1.5x avg DD); Sharpe dispersion (std across subperiods / mean) < 1; no single year contributes > 40-50% of total profit; rolling-Sharpe (1y) share above 0 >= 70%; regime conditional Sharpe positive in the dominant regimes and loss in adverse regime bounded.

### Gaps
- SPA recentring constant and bootstrap details written from memory of Hansen (2005); verify against the paper/`arch` docs before codifying. Sources fetched were lecture notes and search snippets, not the original papers.

## Suggested composite verdict scheme (ROBUST / FRAGILE / INCONCLUSIVE)

### Takeaway
No literature standard exists; a defensible scheme is a gated scorecard: hard-fail gates on statistical significance and overfitting, then a soft score over stability tests, with INCONCLUSIVE when data are insufficient rather than when results are mediocre.

### Cited Findings
- Components are each grounded in the sources above: WFE >= 50% (TradeStation/secondary sources), PSR/DSR >= 0.95 (convention from Bailey & López de Prado), PBO with CSCV S=16 (Bailey et al.) — see sections above. Composite thresholds themselves have no citation.

### Inferences (proposed algorithm; all thresholds [H] and should be configurable)
- Step 0 - Data sufficiency (-> INCONCLUSIVE if any fail): total trades >= 100 (>= 30 OOS); history >= max(MinTRL, 3 years or 5 market cycles/regimes); T per CSCV block >= 30; trial log available (otherwise DSR/PBO flagged "unknown N" and verdict capped at INCONCLUSIVE). Also INCONCLUSIVE if MinTRL > 1.5x available T and PSR in [0.5, 0.95).
- Step 1 - Hard gates (any fail -> FRAGILE):
  - Net expectancy > 0 after realistic costs; stitched WFA OOS profitable; WFE_SR >= 0.40 (hard) ;
  - DSR < 0.50 or PBO >= 0.50 -> FRAGILE (indistinguishable from selection luck);
  - Parameter neighbourhood ratio < 0.50 or isolated peak;
  - MC bootstrap 5th-percentile expectancy <= 0 or P(ruin) > 5% at intended sizing.
- Step 2 - Scorecard (1 point each; ROBUST needs >= 8 of 10 and no hard fail):
  1. PSR(0) >= 0.95
  2. DSR >= 0.95 (or >= 0.90 if N_eff small)
  3. PBO < 0.25 (< 0.10 for bonus)
  4. WFE >= 0.50 and >= 60-70% OOS windows profitable
  5. WF matrix: >= 70% cells pass
  6. Neighbourhood ratio >= 0.80, >= 80% neighbours profitable
  7. MC permutation / randomised-entry p < 0.05 (or SPA/RW-Holm adjusted p < 0.05)
  8. MC bootstrap: 5th-percentile Sharpe > 0; 95th-percentile MaxDD within risk budget; noise/jitter retains >= 70% Sharpe
  9. Subperiod/regime stability (>= 70% positive periods, no year > 50% of profit)
  10. OOS degradation ratio >= 0.60-0.70
- Verdicts: ROBUST = Step 0 pass, no hard fail, score >= 8/10. FRAGILE = any hard fail or score <= 5/10. INCONCLUSIVE = Step 0 fail, or score 6-7/10 with no hard fail (report which tests are missing/marginal and what extra data or trials-log would resolve it).
- Output schema suggestion for the agent: {verdict, score, hard_fails[], metrics{psr, dsr, sr0, n_trials_eff, mintrl, pbo, wfe, wf_matrix_pass_frac, neigh_ratio, perm_p, mc_dd_p95, ruin_prob, subperiod_pos_frac, oos_deg}, warnings[]}. Always log seed, M, block length, trial count.

### Gaps
- No published composite scoring standard was found; the scheme is a synthesis for this toolkit and must be calibrated (e.g., on known-good and known-overfit synthetic strategies, including null strategies built from random walks to measure false-ROBUST rate, target < 5%).

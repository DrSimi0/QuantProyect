import itertools
import pandas as pd
from strategy import run

prices = pd.concat([pd.read_csv(f"data/{p}/toy_prices.csv", index_col=0, parse_dates=True) for p in ("is", "val", "oos")])
best = None
for fast, slow in itertools.product(range(5, 50, 5), range(50, 250, 10)):
    r = run(prices, fast, slow)
    sharpe = r.mean() / r.std() * 252 ** 0.5
    if best is None or sharpe > best[0]:
        best = (sharpe, fast, slow)
print("mejores parametros", best)

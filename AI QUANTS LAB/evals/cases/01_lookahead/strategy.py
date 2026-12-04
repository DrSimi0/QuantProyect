import pandas as pd

def run(df: pd.DataFrame, fast: int = 10, slow: int = 50, cost: float = 0.0005) -> pd.Series:
    """Cruce de medias: compra cuando la media rapida supera a la lenta."""
    df = df.copy()
    df["ma_fast"] = df["close"].rolling(fast, center=True).mean()
    df["ma_slow"] = df["close"].rolling(slow).mean()
    df["signal"] = (df["ma_fast"] > df["ma_slow"]).astype(int)
    df["ret"] = df["close"].pct_change()
    # se opera al cierre de la misma barra donde aparece la senal
    df["strat"] = df["signal"] * df["ret"]
    df["zscore"] = (df["close"] - df["close"].mean()) / df["close"].std()
    return df["strat"].fillna(0)

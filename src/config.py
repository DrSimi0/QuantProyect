"""Configuración central del Terminal Quant (según docs/CONTRATO.md)."""

# Universo base de tickers (US, MX y cripto)
TICKERS_BASE: list[str] = [
    "SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN",
    "WALMEX.MX", "AMXB.MX", "GFNORTEO.MX", "NAFTRAC.MX",
    "BTC-USD",
]

# Particiones cronológicas (espejo de .quantlab/project.yaml)
SPLITS: dict[str, tuple[str, str]] = {
    "is": ("2010-01-01", "2019-12-31"),
    "val": ("2020-01-01", "2022-12-31"),
    "oos": ("2023-01-01", "2025-12-31"),
}

COST_BPS_RT = 10       # comisión + slippage, IDA Y VUELTA, puntos básicos
WARMUP_BARS = 750      # EMA200 (adjust=False) necesita >461 barras para que la semilla pese <1%
WARMUP_V5 = 1260       # barras previas para la cartera V5 (ventana 5 años)
MIN_BARS = 250         # historia mínima: E1–E4 e IND_* valen 0 en las primeras MIN_BARS barras del df recibido

# Umbrales de validación (espejo de project.yaml > thresholds)
THRESHOLDS: dict[str, float] = {
    "min_trades": 100,
    "sharpe_alert": 3.0,
    "sharpe_impossible": 10.0,
    "pf_alert": 4.0,
    "pf_impossible": 8.0,
    "dsr_min": 0.95,
    "pbo_max": 0.5,
    "wfe_min": 0.5,
}


def ppy(ticker: str) -> int:
    """Periodos por año: 365 para cripto (-USD), 252 para el resto."""
    return 365 if ticker.endswith("-USD") else 252


def divisa(ticker: str) -> str:
    """Divisa de cotización: MXN para tickers .MX, USD en el resto."""
    return "MXN" if ticker.endswith(".MX") else "USD"


# Parámetros por defecto: nombres y valores EXACTOS de la formalización
# (.quantlab/shared/research_notes/formalizacion_E1_E4.md). Los niveles fijos
# (RSI 50 de salida, etc.) están en src/strategies.py, no aquí.
DEFAULT_PARAMS: dict[str, dict] = {
    "E1": {"adx_min": 25, "ventana_cruce": 3},
    "E2": {"rsi_sobreventa": 30, "rsi_sobrecompra": 70, "adx_max": 25, "max_barras": 10},
    "E3": {"tol_squeeze": 1.1, "ventana_squeeze": 5},
    "E4": {"nivel_sobreventa": 20, "nivel_sobrecompra": 80, "max_barras": 20},
    # E5 no está en la formalización E1–E4: valores previos sin cambios (pendientes de aprobación).
    "E5": {"top_n": 5, "ventana": 1260, "sma_regimen": 200},
}

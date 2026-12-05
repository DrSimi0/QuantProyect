"""Tests de scripts/run_caso.py.

La mayoría corre en --dry-run (datos sintéticos, sin red y sin registro). Los tests que necesitan
registrar o exportar sustituyen `_obtener` por datos sintéticos (nunca descargan nada).
Un fixture autouse aísla todo: la raíz del proyecto (RAIZ_PROYECTO) y la carpeta de exportación
(CARPETA_APP) apuntan a tmp_path y `descargar` está bloqueada. Los tests de VAL/OOS parchean
RAIZ_PROYECTO (no usan --raiz). No crea archivos UNLOCK_*: el desbloqueo se simula con monkeypatch.
"""
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO / "scripts"))

import run_caso  # noqa: E402
from quantlab import ledger  # noqa: E402
from src.backtester import backtest  # noqa: E402
from src.config import DEFAULT_PARAMS, SPLITS  # noqa: E402
from src.robustness import veredicto  # noqa: E402


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    """Nada toca la red, la raíz real ni data/oficial real: todo va a tmp_path."""
    def descarga_bloqueada(*args, **kwargs):
        raise AssertionError("descarga real bloqueada en tests")
    monkeypatch.setattr(run_caso, "descargar", descarga_bloqueada)
    monkeypatch.setattr(run_caso, "RAIZ_PROYECTO", tmp_path / "raiz")
    monkeypatch.setattr(run_caso, "CARPETA_APP", tmp_path / "app_oficial")


@pytest.fixture
def raiz(tmp_path):
    """Raíz de proyecto falsa (es RAIZ_PROYECTO parcheada): solo .quantlab/ vacío."""
    r = tmp_path / "raiz"
    (r / ".quantlab").mkdir(parents=True)
    return r


def _argv_base(salida, *extra):
    return ["--dry-run", "--sims", "20", "--salida", str(salida), *extra]


def _datos_sinteticos(monkeypatch):
    """Sustituye la descarga por datos sintéticos (sin red), también en modo no dry-run."""
    def fake(ticker, particion, dry_run):
        return run_caso._sintetico(ticker, pd.Timestamp(SPLITS[particion][1]))
    monkeypatch.setattr(run_caso, "_obtener", fake)


def _desbloqueo(monkeypatch):
    monkeypatch.setattr(run_caso, "_hay_desbloqueo", lambda particion, r: True)


def _congelar(raiz, estrategias=("E1",), cambios=None):
    (raiz / "reports" / "caso_is").mkdir(parents=True, exist_ok=True)
    cambios = cambios or {}
    congelada = {"estrategias": {e: {**DEFAULT_PARAMS[e], **cambios.get(e, {})} for e in estrategias}}
    (raiz / "reports" / "caso_is" / "config_congelada.json").write_text(json.dumps(congelada), encoding="utf-8")


def _leer_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _n_trials(raiz):
    return len(ledger.read_jsonl(raiz / ".quantlab" / "trials.jsonl"))


def test_dry_run_is_crea_salidas_y_no_registra(tmp_path, raiz):
    salida = tmp_path / "out_is"
    code = run_caso.main(_argv_base(salida, "--particion", "is",
                                    "--tickers", "SPY", "QQQ", "--estrategias", "E1", "E2"))
    assert code == 0
    for nombre in ["resumen.json", "resumen.csv", "resumen.md", "equity_SPY.csv", "equity_QQQ.csv",
                   "trades_SPY.csv", "trades_QQQ.csv", "config_congelada_propuesta.json"]:
        assert (salida / nombre).is_file(), nombre
    # Nunca se escribe config_congelada.json: congelar lo decide el usuario
    assert not (salida / "config_congelada.json").exists()
    # Dry-run no registra ensayos ni exporta
    assert not (raiz / ".quantlab" / "trials.jsonl").exists()
    assert not run_caso.CARPETA_APP.exists()

    res = _leer_json(salida / "resumen.json")
    assert res["dry_run"] is True
    assert {f["divisa"] for f in res["filas"]} == {"USD"}
    assert res["agregado"]["E1"]["veredicto"] in {"ROBUSTA", "FRAGIL", "NO_CONCLUYENTE"}
    assert res["sensibilidad"]["E1"]["ejes"] == ["adx_min", "ventana_cruce"]
    # K = 2 estrategias x (1 + 8 puntos no centrales) = 18
    assert res["k_dsr"] == 18
    assert "K=18" in res["nota_dsr"]
    assert res["registros_trials_total"] == 0

    lineas = (salida / "resumen.md").read_text(encoding="utf-8").splitlines()
    assert len(lineas) <= 80
    assert "SINTETICOS" in lineas[1]
    assert any("FX" in linea and "SIN conversion" in linea for linea in lineas)


def test_dry_run_salida_por_defecto_es_dryrun(raiz):
    code = run_caso.main(["--dry-run", "--sims", "20", "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    assert (raiz / "reports" / "caso_is_dryrun" / "resumen.json").is_file()
    assert not (raiz / "reports" / "caso_is").exists()


def test_dry_run_no_exporta(tmp_path, raiz):
    code = run_caso.main(_argv_base(tmp_path / "o", "--tickers", "SPY", "--estrategias", "E1"))
    assert code == 0
    assert not run_caso.CARPETA_APP.exists()


# ==========================================
# Punto 1: VAL/OOS solo en la raíz real
# ==========================================
def test_val_rechazada_sin_desbloqueo(tmp_path, raiz):
    salida = tmp_path / "out_val"
    code = run_caso.main(_argv_base(salida, "--particion", "val", "--tickers", "SPY"))
    assert code != 0
    assert not salida.exists()


def test_val_rechazada_si_ya_hay_ensayos_de_la_particion(tmp_path, raiz, monkeypatch):
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    registro = {"strategy": "E2", "partition": "val", "params": {**DEFAULT_PARAMS["E2"], "ticker": "SPY"}}
    (raiz / ".quantlab" / "trials.jsonl").write_text(json.dumps(registro) + "\n", encoding="utf-8")

    salida = tmp_path / "out_val"
    code = run_caso.main(_argv_base(salida, "--particion", "val", "--tickers", "SPY", "--estrategias", "E1"))
    assert code != 0
    assert not salida.exists()


def test_val_no_dry_run_con_raiz_distinta_rechazada(tmp_path, raiz, monkeypatch, capsys):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    otra = tmp_path / "otra"
    salida = tmp_path / "out_val"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val", "--tickers", "SPY",
                          "--estrategias", "E1", "--raiz", str(otra)])
    assert code == 2
    assert "VAL/OOS solo en la raíz real del proyecto" in capsys.readouterr().out
    assert not salida.exists()
    assert not (otra / ".quantlab" / "trials.jsonl").exists()


def test_val_no_dry_run_con_raiz_real_permitida(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    salida = tmp_path / "out_val"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val", "--tickers", "SPY",
                          "--estrategias", "E1", "--raiz", str(raiz)])
    assert code == 0
    assert _n_trials(raiz) == 1


def test_is_no_dry_run_con_otra_raiz_permitida(tmp_path, monkeypatch):
    _datos_sinteticos(monkeypatch)
    otra = tmp_path / "otra"
    salida = tmp_path / "out_is"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--raiz", str(otra), "--tickers", "SPY",
                          "--estrategias", "E1"])
    assert code == 0
    assert _n_trials(otra) == 9


def test_val_aceptada_con_desbloqueo_y_config_congelada(tmp_path, raiz, monkeypatch):
    _desbloqueo(monkeypatch)
    _congelar(raiz)

    salida = tmp_path / "out_val"
    code = run_caso.main(_argv_base(salida, "--particion", "val", "--tickers", "SPY", "--estrategias", "E1"))
    assert code == 0
    assert (salida / "resumen.json").is_file()
    assert not (salida / "config_congelada_propuesta.json").exists()  # solo en IS
    res = _leer_json(salida / "resumen.json")
    assert res["parametros"]["E1"] == DEFAULT_PARAMS["E1"]
    assert res["sensibilidad"] == {}  # sin sensibilidad fuera de IS
    assert _n_trials(raiz) == 0       # dry-run: no registra


# ==========================================
# Punto 2: registro tras resumen.json, antes del resto de salidas
# ==========================================
def test_val_registra_al_final_con_approved_y_exporta(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    salida = tmp_path / "out_val"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    registros = ledger.read_jsonl(raiz / ".quantlab" / "trials.jsonl")
    assert len(registros) == 1
    assert registros[0]["partition"] == "val" and registros[0]["agent"] == "run_caso:corrida"
    assert (run_caso.CARPETA_APP / "caso_val" / "resumen.json").is_file()


def test_val_registra_tras_resumen_json_y_antes_de_csv_md(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    salida = tmp_path / "out_val"
    estado = []

    def espia(**kwargs):
        estado.append({n: (salida / n).is_file() for n in ["resumen.json", "resumen.csv", "resumen.md"]})
    monkeypatch.setattr(run_caso.ledger, "log_trial", espia)

    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    assert estado == [{"resumen.json": True, "resumen.csv": False, "resumen.md": False}]


def test_val_fallo_antes_de_resumen_no_registra(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    llamadas = []
    monkeypatch.setattr(run_caso.ledger, "log_trial", lambda **kw: llamadas.append(kw))

    def falla(*args, **kwargs):
        raise RuntimeError("fallo simulado")
    monkeypatch.setattr(run_caso, "_agregar", falla)

    salida = tmp_path / "out_val"
    with pytest.raises(RuntimeError):
        run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val",
                       "--tickers", "SPY", "--estrategias", "E1"])
    assert llamadas == []
    assert not (salida / "resumen.json").exists()
    assert not (raiz / ".quantlab" / "trials.jsonl").exists()


def test_val_fallo_despues_de_resumen_ya_registrado(tmp_path, raiz, monkeypatch):
    """Si falla una salida posterior a resumen.json, el registro ya está hecho (partición marcada como usada)."""
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    llamadas = []
    monkeypatch.setattr(run_caso.ledger, "log_trial", lambda **kw: llamadas.append(kw))

    def falla(*args, **kwargs):
        raise RuntimeError("fallo simulado en md")
    monkeypatch.setattr(run_caso, "_escribir_md", falla)

    salida = tmp_path / "out_val"
    with pytest.raises(RuntimeError):
        run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val",
                       "--tickers", "SPY", "--estrategias", "E1"])
    assert len(llamadas) == 1
    assert (salida / "resumen.json").is_file()


# ==========================================
# Punto 3: hash de la config congelada y un solo uso por partición
# ==========================================
def test_val_guarda_hash_de_config_congelada(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    salida = tmp_path / "out_val"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    esperado = hashlib.sha256((raiz / "reports" / "caso_is" / "config_congelada.json").read_bytes()).hexdigest()
    assert _leer_json(salida / "resumen.json")["config_congelada_sha256"] == esperado


def test_val_segunda_corrida_rechazada_aunque_config_cambie(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    assert run_caso.main(["--sims", "20", "--salida", str(tmp_path / "v1"), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"]) == 0
    n1 = _n_trials(raiz)

    _congelar(raiz, cambios={"E1": {"adx_min": 30}})   # config distinta
    salida2 = tmp_path / "v2"
    code = run_caso.main(["--sims", "20", "--salida", str(salida2), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 2
    assert not salida2.exists()
    assert _n_trials(raiz) == n1


def _registrar_raw(raiz, registro):
    with (raiz / ".quantlab" / "trials.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(registro) + "\n")


def test_run_caso_bloqueada_por_ensayo_e1_e4_previo_de_la_particion(raiz, monkeypatch):
    _desbloqueo(monkeypatch)
    _congelar(raiz, estrategias=("E1", "E2"))
    ledger.log_trial(strategy="E1", params={}, metrics={}, partition="val", root=raiz, approved_by_user=True)
    with pytest.raises(run_caso.RechazoError, match="E1-E4"):
        run_caso._verificar_particion("val", ["E1", "E2"], raiz)


def test_run_caso_bloqueada_por_marcador_abortado_de_la_familia(raiz, monkeypatch):
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    ledger.log_trial(strategy="run_caso", params={}, metrics={}, partition="val", root=raiz,
                     approved_by_user=True)
    with pytest.raises(run_caso.RechazoError):
        run_caso._verificar_particion("val", ["E1"], raiz)


def test_run_caso_no_bloqueada_por_ensayo_v5_de_la_misma_particion(raiz, monkeypatch):
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    ledger.log_trial(strategy="V5", params={}, metrics={}, partition="val", root=raiz, approved_by_user=True)
    assert run_caso._verificar_particion("val", ["E1"], raiz) is not None


def test_run_caso_ignora_registros_correction(raiz, monkeypatch):
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    _registrar_raw(raiz, {"type": "correction", "strategy": "E1", "partition": "val"})
    assert run_caso._verificar_particion("val", ["E1"], raiz) is not None


# ==========================================
# Punto 4: documentación de K y pesos
# ==========================================
def test_documentacion_de_K_pesos_y_registros(tmp_path, raiz):
    salida = tmp_path / "out"
    assert run_caso.main(_argv_base(salida, "--tickers", "SPY", "--estrategias", "E1")) == 0
    res = _leer_json(salida / "resumen.json")
    assert "tickers no son configuraciones" in res["k_definicion"].lower()
    assert "no cuentan en K" in res["nota_dsr"]
    assert res["metodo_agregado"]["pesos"].startswith("1/N_t")
    md = (salida / "resumen.md").read_text(encoding="utf-8")
    assert "1/N_t" in md and "registros totales en trials.jsonl" in md


def test_punto_central_no_se_registra_y_k_es_36_con_cuatro_estrategias(raiz, tmp_path, monkeypatch):
    _datos_sinteticos(monkeypatch)
    salida = tmp_path / "out"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--tickers", "SPY"])
    assert code == 0
    res = _leer_json(salida / "resumen.json")
    assert res["k_dsr"] == 36
    assert res["ensayos_registrados"] == 4 * 9      # corridas (4) + sensibilidad no central (4 x 8)
    assert res["registros_trials_total"] == 4 * 9

    trials = ledger.read_jsonl(raiz / ".quantlab" / "trials.jsonl")
    sens = [t for t in trials if t["agent"] == "run_caso:sensibilidad"]
    assert len(sens) == 4 * 8
    assert len([t for t in trials if t["agent"] == "run_caso:corrida"]) == 4
    for t in sens:
        centro = {**DEFAULT_PARAMS[t["strategy"]], "ticker": "SPY"}
        assert t["params"] != centro
    assert "K=36" in res["nota_dsr"]


def test_reejecucion_no_vuelve_a_registrar(raiz, tmp_path, monkeypatch):
    _datos_sinteticos(monkeypatch)
    base = ["--sims", "20", "--tickers", "SPY", "--estrategias", "E1"]
    assert run_caso.main([*base, "--salida", str(tmp_path / "o1")]) == 0
    n1 = _n_trials(raiz)
    assert n1 == 9

    assert run_caso.main([*base, "--salida", str(tmp_path / "o2")]) == 0
    assert _n_trials(raiz) == n1
    res2 = _leer_json(tmp_path / "o2" / "resumen.json")
    assert res2["ensayos_registrados"] == 0
    assert res2["ensayos_ya_registrados"] == 9


# ==========================================
# Punto 5: exposición, trades y profit factor
# ==========================================
def test_exposicion_es_posicion_efectiva_long_only_y_coincide_con_curva():
    rec = run_caso._sintetico("TEST", pd.Timestamp("2015-12-31"))
    inicio = rec.index[300]
    senal = pd.Series(0.0, index=rec.index)
    senal.iloc[280:320] = 1.0
    senal.iloc[400:450] = -1.0     # corto: en long-only no es exposición
    senal.iloc[500:520] = 0.5
    pe = run_caso._posicion_efectiva(senal, rec.index)

    ev = pe[pe.index >= inicio]
    esperado = float((ev != 0).mean())
    assert run_caso._exposicion(pe, inicio) == pytest.approx(esperado)
    # misma posición que usa la curva (backtest)
    res = backtest(rec, senal, cost_bps=10, ppy=252, long_only=True, inicio=inicio)
    assert res["metricas"]["exposicion"] == pytest.approx(esperado)
    # la señal cruda (sin recorte ni desplazamiento) daría otro valor
    crudo = float((senal[senal.index >= inicio] != 0).mean())
    assert abs(crudo - esperado) > 1e-9


def test_marcar_abierto_solo_si_sigue_con_posicion_al_final():
    rec = run_caso._sintetico("TEST", pd.Timestamp("2015-12-31"))
    inicio = rec.index[300]

    abierta = pd.Series(0.0, index=rec.index)
    abierta.iloc[290:] = 1.0
    res = backtest(rec, abierta, cost_bps=10, ppy=252, long_only=True, inicio=inicio)
    tr = run_caso._marcar_abierto(res["trades"], run_caso._posicion_efectiva(abierta, rec.index), inicio)
    assert len(tr) == 1 and bool(tr["abierto"].iloc[0]) is True

    cerrada = pd.Series(0.0, index=rec.index)
    cerrada.iloc[290:320] = 1.0
    res = backtest(rec, cerrada, cost_bps=10, ppy=252, long_only=True, inicio=inicio)
    tr = run_caso._marcar_abierto(res["trades"], run_caso._posicion_efectiva(cerrada, rec.index), inicio)
    assert len(tr) == 1 and bool(tr["abierto"].iloc[0]) is False


def test_profit_factor():
    assert run_caso._profit_factor([0.1, -0.05, 0.2]) == pytest.approx(6.0)
    assert run_caso._profit_factor([0.1, 0.2]) is None      # sin pérdidas: indefinido
    assert run_caso._profit_factor([-0.1]) == 0.0
    assert run_caso._profit_factor([]) is None


def test_trades_csv_y_profit_factor_en_resumen(tmp_path, raiz):
    salida = tmp_path / "out"
    assert run_caso.main(_argv_base(salida, "--tickers", "SPY", "--estrategias", "E1")) == 0
    res = _leer_json(salida / "resumen.json")
    tr = pd.read_csv(salida / "trades_SPY.csv")
    assert list(tr.columns) == ["estrategia", "ticker", "entrada", "salida", "ret", "abierto"]
    assert set(tr["estrategia"]) <= {"E1"}
    assert len(tr) == res["filas"][0]["n_trades"]

    gan, per = tr.loc[tr["ret"] > 0, "ret"].sum(), -tr.loc[tr["ret"] < 0, "ret"].sum()
    pf = res["agregado"]["E1"]["profit_factor"]
    if per == 0:
        assert pf is None
    else:
        assert pf == pytest.approx(gan / per, rel=1e-4)


# ==========================================
# Punto 6: exportación para la app (no dry-run)
# ==========================================
def test_is_no_dry_run_exporta_resultados_oficiales(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    salida = tmp_path / "out_is"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    destino = run_caso.CARPETA_APP / "caso_is"
    for nombre in ["resumen.json", "resumen.md", "equity_SPY.csv", "trades_SPY.csv"]:
        assert (destino / nombre).is_file(), nombre
        assert (destino / nombre).read_bytes() == (salida / nombre).read_bytes()
    assert not (destino / "config_congelada_propuesta.json").exists()


# ==========================================
# Resto de reglas (sin cambios)
# ==========================================
def test_estrategia_e5_no_admitida():
    with pytest.raises(SystemExit):
        run_caso._parser().parse_args(["--estrategias", "E5"])


def test_ticker_que_falla_no_aborta(tmp_path, raiz, monkeypatch):
    original = run_caso._obtener

    def falla_qqq(ticker, particion, dry_run):
        if ticker == "QQQ":
            raise ConnectionError("sin red")
        return original(ticker, particion, dry_run)
    monkeypatch.setattr(run_caso, "_obtener", falla_qqq)

    salida = tmp_path / "out"
    code = run_caso.main(_argv_base(salida, "--tickers", "SPY", "QQQ", "--estrategias", "E1"))
    assert code == 0
    res = _leer_json(salida / "resumen.json")
    assert [x["ticker"] for x in res["excluidos"]] == ["QQQ"]
    assert "sin red" in res["excluidos"][0]["motivo"]
    assert {f["ticker"] for f in res["filas"]} == {"SPY"}
    assert res["agregado"]["E1"]["tickers"] == 1


def test_ticker_sin_historia_se_excluye_con_motivo(tmp_path, raiz, monkeypatch):
    original = run_caso._obtener

    def vacio_qqq(ticker, particion, dry_run):
        if ticker == "QQQ":
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"], dtype=float)
        return original(ticker, particion, dry_run)
    monkeypatch.setattr(run_caso, "_obtener", vacio_qqq)

    salida = tmp_path / "out"
    assert run_caso.main(_argv_base(salida, "--tickers", "SPY", "QQQ", "--estrategias", "E1")) == 0
    res = _leer_json(salida / "resumen.json")
    assert [x["ticker"] for x in res["excluidos"]] == ["QQQ"]
    assert res["excluidos"][0]["motivo"]


def test_tickers_duplicados_se_eliminan(tmp_path, raiz):
    salida = tmp_path / "out"
    code = run_caso.main(_argv_base(salida, "--tickers", "SPY", "spy", "SPY", "QQQ", "--estrategias", "E1"))
    assert code == 0
    res = _leer_json(salida / "resumen.json")
    assert res["tickers_solicitados"] == ["SPY", "QQQ"]
    assert len(res["filas"]) == 2
    assert {f["ticker"] for f in res["filas"]} == {"SPY", "QQQ"}


def test_agregado_excluye_ppy_365(tmp_path, raiz):
    salida = tmp_path / "out"
    code = run_caso.main(_argv_base(salida, "--tickers", "SPY", "BTC-USD", "--estrategias", "E1"))
    assert code == 0
    res = _leer_json(salida / "resumen.json")
    agg = res["agregado"]["E1"]
    assert agg["tickers_agregado"] == ["SPY"]
    assert agg["excluidos_agregado"] == ["BTC-USD"]
    assert agg["ppy_agregado"] == 252
    assert {f["ticker"] for f in res["filas"]} == {"SPY", "BTC-USD"}
    assert any(f["ticker"] == "BTC-USD" and f["en_agregado"] is False for f in res["filas"])


def test_serie_agregada_pesos_dinamicos_y_calendario():
    cal = pd.bdate_range("2020-01-01", periods=6)
    a = pd.Series([0.01, 0.02, 0.03, 0.04, 0.05, 0.06], index=cal)
    b = pd.Series([0.10, 0.20, 0.30], index=cal[3:])          # B empieza en la barra 3
    s = run_caso._serie_agregada({"A": a, "B": b}, cal)
    assert s.iloc[0] == pytest.approx(0.01)                    # antes de B: sin dilución con ceros
    assert s.iloc[3] == pytest.approx((0.04 + 0.10) / 2)

    b_huecos = pd.Series([0.10, 0.30], index=[cal[3], cal[5]])  # B sin cotización en cal[4]
    s2 = run_caso._serie_agregada({"A": a, "B": b_huecos}, cal)
    assert s2.iloc[4] == pytest.approx((0.05 + 0.0) / 2)        # dentro de su ventana cuenta en N


def test_serie_agregada_conserva_retorno_de_fecha_fuera_de_calendario():
    cal = pd.bdate_range("2020-01-01", periods=6)
    # B tiene un día extra (12:00 del día cal[2]) fuera del calendario: su retorno se asigna a cal[3]
    idx_b = pd.DatetimeIndex([cal[0], cal[1], cal[2], cal[2] + pd.Timedelta(hours=12), cal[3], cal[4], cal[5]])
    b = pd.Series([0.01, 0.02, 0.03, 0.005, 0.04, 0.05, 0.06], index=idx_b)
    s = run_caso._serie_agregada({"B": b}, cal)
    assert len(s) == len(cal)
    assert s.iloc[2] == pytest.approx(0.03)
    assert s.iloc[3] == pytest.approx(1.005 * 1.04 - 1)       # extra compuesto con la barra de cal[3]
    # el retorno total de B se conserva en el agregado
    assert (1 + s).prod() == pytest.approx((1 + b).prod())
    # con un segundo ticker plano (pesos 1/2) el día extra sigue contando sin perderse
    a = pd.Series(0.0, index=cal)
    s2 = run_caso._serie_agregada({"A": a, "B": b}, cal)
    assert (1 + 2 * s2).prod() == pytest.approx((1 + b).prod())


def test_sin_spy_se_omite_sensibilidad_con_aviso(tmp_path, raiz, monkeypatch):
    original = run_caso._obtener

    def sin_spy(ticker, particion, dry_run):
        if ticker == "SPY":
            raise ConnectionError("sin red para SPY")
        return original(ticker, particion, dry_run)
    monkeypatch.setattr(run_caso, "_obtener", sin_spy)

    salida = tmp_path / "out"
    code = run_caso.main(_argv_base(salida, "--tickers", "QQQ", "--estrategias", "E1"))
    assert code == 0
    res = _leer_json(salida / "resumen.json")
    assert res["sensibilidad"] == {}
    assert any("Sensibilidad omitida" in a for a in res["avisos"])
    assert res["agregado"] == {}                 # sin SPY no hay calendario base


# ==========================================
# Veredicto: wfe solo aplica en IS
# ==========================================
_BUENO = {"n_trades": 100, "dsr": 0.97, "p_valor": 0.01, "sharpe_mc_p5": 0.1}


def test_veredicto_sin_wfe_fuera_de_is_no_es_no_concluyente():
    res = {**_BUENO, "wfe": None}
    assert veredicto(res, aplica_wfe=False)[0] == "ROBUSTA"
    assert veredicto(res)[0] == "NO_CONCLUYENTE"          # comportamiento por defecto sin cambios


def test_veredicto_sin_wfe_fuera_de_is_no_es_fragil():
    res = {**_BUENO, "dsr": 0.1, "wfe": None}              # falla por DSR, no por wfe
    v, motivos = veredicto(res, aplica_wfe=False)
    assert v == "FRAGIL"
    assert not any("wfe" in m for m in motivos)
    assert veredicto(res)[0] == "FRAGIL"                   # por defecto también, pero con wfe en 'ausentes'
    assert any("wfe" in m for m in veredicto(res)[1])


def test_run_caso_pasa_aplica_wfe_segun_particion(tmp_path, raiz, monkeypatch):
    llamadas = []
    original = run_caso.veredicto

    def espia(res, aplica_wfe=True):
        llamadas.append(aplica_wfe)
        return original(res, aplica_wfe=aplica_wfe)
    monkeypatch.setattr(run_caso, "veredicto", espia)
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)

    code = run_caso.main(["--sims", "20", "--salida", str(tmp_path / "val"), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    assert llamadas == [False]

    assert run_caso.main(_argv_base(tmp_path / "is", "--tickers", "SPY", "--estrategias", "E1")) == 0
    assert llamadas == [False, True]


# ==========================================
# Punto 7: VAL/OOS con todos los tickers excluidos
# ==========================================
def _todo_falla(monkeypatch):
    """Simula que la descarga falla para todos los tickers (sin red)."""
    def falla(ticker, particion, dry_run):
        raise ConnectionError("sin red simulada")
    monkeypatch.setattr(run_caso, "_obtener", falla)


def test_val_sin_tickers_evaluables_aborta_sin_salidas(tmp_path, raiz, monkeypatch, capsys):
    _todo_falla(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    salida = tmp_path / "out_val"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--particion", "val",
                          "--tickers", "SPY", "QQQ", "--estrategias", "E1"])
    assert code == 3
    assert not salida.exists()
    assert not run_caso.CARPETA_APP.exists()
    assert "ABORTADO" in capsys.readouterr().out

    registros = ledger.read_jsonl(raiz / ".quantlab" / "trials.jsonl")
    assert len(registros) == 1
    assert registros[0]["partition"] == "val"
    assert registros[0]["metrics"]["abortado"] is True
    assert "sin red simulada" in registros[0]["metrics"]["motivo"]


def test_val_abortada_queda_como_usada(tmp_path, raiz, monkeypatch):
    _todo_falla(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    assert run_caso.main(["--sims", "20", "--salida", str(tmp_path / "v1"), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"]) == 3
    n1 = _n_trials(raiz)

    _datos_sinteticos(monkeypatch)              # ahora sí hay datos, pero la partición ya se usó
    salida2 = tmp_path / "v2"
    code = run_caso.main(["--sims", "20", "--salida", str(salida2), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 2
    assert not salida2.exists()
    assert _n_trials(raiz) == n1


# ==========================================
# Métricas estrategia vs B&H por fila, agregado (json/csv) y tablas de resumen.md
# ==========================================
CLAVES_CASO_BH = ["retorno_total", "retorno_bh", "vol_anual", "vol_bh", "max_dd", "max_dd_bh",
                  "sharpe", "sharpe_bh", "cagr", "cagr_bh", "sortino", "sortino_bh",
                  "n_trades", "n_trades_bh", "win_rate", "win_rate_bh", "exposicion", "exposicion_bh",
                  "profit_factor", "profit_factor_bh"]


def test_resumen_caso_claves_estrategia_y_bh_por_fila_agregado_y_csv(tmp_path, raiz):
    salida = tmp_path / "out"
    code = run_caso.main(_argv_base(salida, "--tickers", "SPY", "AAPL", "WALMEX.MX",
                                    "--estrategias", "E1", "E2"))
    assert code == 0
    res = _leer_json(salida / "resumen.json")
    assert len(res["filas"]) == 6
    for f in res["filas"]:
        assert set(CLAVES_CASO_BH) <= f.keys(), f["ticker"]
        assert f["divisa"] == ("MXN" if f["ticker"].endswith(".MX") else "USD")
    for e in ["E1", "E2"]:
        agg = res["agregado"][e]
        assert set(CLAVES_CASO_BH) <= agg.keys()
        assert agg["divisas"] == ["MXN", "USD"] and agg["mezcla_divisas"] is True

    csv = pd.read_csv(salida / "resumen.csv")
    assert set(CLAVES_CASO_BH + ["divisa"]) <= set(csv.columns)
    agr = csv[csv["ticker"] == "AGREGADO"]
    assert sorted(agr["estrategia"]) == ["E1", "E2"]
    assert len(csv) == 8                       # 6 filas ticker x estrategia + 2 agregados
    for e in ["E1", "E2"]:
        fila = agr[agr["estrategia"] == e].iloc[0]
        assert fila["sharpe"] == pytest.approx(res["agregado"][e]["sharpe"], rel=1e-6)
        assert fila["retorno_bh"] == pytest.approx(res["agregado"][e]["retorno_bh"], rel=1e-6)


def test_agregado_de_un_solo_ticker_coincide_con_su_fila(tmp_path, raiz):
    """Con un único ticker el equiponderado es ese ticker: estrategia y B&H deben coincidir con la fila."""
    salida = tmp_path / "out"
    assert run_caso.main(_argv_base(salida, "--tickers", "SPY", "--estrategias", "E1")) == 0
    res = _leer_json(salida / "resumen.json")
    fila, agg = res["filas"][0], res["agregado"]["E1"]
    for clave in ["retorno_total", "vol_anual", "max_dd", "sharpe", "cagr", "sortino", "win_rate", "profit_factor",
                  "retorno_bh", "vol_bh", "max_dd_bh", "sharpe_bh", "cagr_bh", "sortino_bh", "win_rate_bh"]:
        assert agg[clave] == pytest.approx(fila[clave], rel=1e-6, abs=1e-9), clave
    assert agg["n_trades_bh"] == 1 and agg["exposicion_bh"] == 1.0


def test_md_tablas_estrategia_vs_bh_por_ticker(tmp_path, raiz):
    salida = tmp_path / "out"
    assert run_caso.main(_argv_base(salida, "--tickers", "SPY", "AAPL", "WALMEX.MX",
                                    "--estrategias", "E1", "E2")) == 0
    lineas = (salida / "resumen.md").read_text(encoding="utf-8").splitlines()
    assert any(l.startswith("## Estrategia vs B&H, agregado por estrategia") for l in lineas)
    assert any(l.startswith("## Estrategia vs B&H por ticker (SPY, AAPL, WALMEX.MX)") for l in lineas)
    for ticker, divisa in [("SPY", "USD"), ("AAPL", "USD"), ("WALMEX.MX", "MXN")]:
        assert f"**{ticker} ({divisa})**" in lineas
    assert sum(l == "| Serie | Retorno total | Vol anual | Max DD | Sharpe |" for l in lineas) == 3
    assert sum(l.startswith("| B&H |") for l in lineas) == 3
    assert len(lineas) <= 80


def test_md_indica_tickers_no_evaluados(tmp_path, raiz):
    salida = tmp_path / "out"
    assert run_caso.main(_argv_base(salida, "--tickers", "SPY", "--estrategias", "E1")) == 0
    texto = (salida / "resumen.md").read_text(encoding="utf-8")
    assert "- AAPL: no evaluado (no solicitado en esta corrida)" in texto
    assert "- WALMEX.MX: no evaluado (no solicitado en esta corrida)" in texto


def test_is_no_dry_run_exporta_tambien_resumen_csv(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    salida = tmp_path / "out_is"
    code = run_caso.main(["--sims", "20", "--salida", str(salida), "--tickers", "SPY", "--estrategias", "E1"])
    assert code == 0
    destino = run_caso.CARPETA_APP / "caso_is"
    assert (destino / "resumen.csv").read_bytes() == (salida / "resumen.csv").read_bytes()


# ==========================================
# Recálculo de simulaciones (--recalcular-sims)
# ==========================================
def _oficial_val(tmp_path, raiz, monkeypatch, sims=20):
    """Corrida VAL normal (registra 1 ensayo y exporta data/oficial/caso_val/resumen.json). Devuelve esa ruta."""
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    assert run_caso.main(["--sims", str(sims), "--salida", str(tmp_path / "v1"), "--particion", "val",
                          "--tickers", "SPY", "--estrategias", "E1"]) == 0
    assert _n_trials(raiz) == 1
    return run_caso.CARPETA_APP / "caso_val" / "resumen.json"


def _recalcular(tmp_path, sims=40, *extra):
    return run_caso.main(["--recalcular-sims", "--sims", str(sims), "--salida", str(tmp_path / "rec"),
                          "--particion", "val", "--tickers", "SPY", "--estrategias", "E1", *extra])


def test_recalculo_pasa_sin_ensayo_nuevo_y_sobrescribe(tmp_path, raiz, monkeypatch):
    ruta = _oficial_val(tmp_path, raiz, monkeypatch, sims=20)
    trials = raiz / ".quantlab" / "trials.jsonl"
    antes_trials = trials.read_bytes()
    llamadas = []
    monkeypatch.setattr(run_caso.ledger, "log_trial", lambda **kw: llamadas.append(kw))

    assert _recalcular(tmp_path, 40) == 0
    assert llamadas == []                              # no registra ensayos
    assert trials.read_bytes() == antes_trials
    res = _leer_json(ruta)
    assert res["sims"] == 40 and res["ensayos_registrados"] == 0
    rec = res["recalculo"]
    assert rec["sims_previas"] == 20 and rec["sims"] == 40
    assert "no es un ensayo nuevo" in rec["nota"]
    assert rec["config_congelada_sha256"] == res["config_congelada_sha256"]
    assert (tmp_path / "rec" / "resumen.json").is_file()
    assert "Recálculo:" in (run_caso.CARPETA_APP / "caso_val" / "resumen.md").read_text(encoding="utf-8")


def test_recalculo_falla_si_cambia_la_config_congelada(tmp_path, raiz, monkeypatch):
    ruta = _oficial_val(tmp_path, raiz, monkeypatch)
    antes_oficial, antes_trials = ruta.read_bytes(), (raiz / ".quantlab" / "trials.jsonl").read_bytes()
    _congelar(raiz, cambios={"E1": {"adx_min": 30}})   # sha256 distinto

    assert _recalcular(tmp_path) == 2
    assert not (tmp_path / "rec").exists()
    assert ruta.read_bytes() == antes_oficial
    assert (raiz / ".quantlab" / "trials.jsonl").read_bytes() == antes_trials


def test_recalculo_falla_sin_resumen_previo(tmp_path, raiz, monkeypatch):
    _datos_sinteticos(monkeypatch)
    _desbloqueo(monkeypatch)
    _congelar(raiz)
    assert _recalcular(tmp_path) == 2
    assert not (tmp_path / "rec").exists()
    assert not (raiz / ".quantlab" / "trials.jsonl").exists()


@pytest.mark.parametrize("campo", ["sharpe", "retorno_total", "n_trades"])
def test_recalculo_aborta_si_difiere_un_valor_puntual(tmp_path, raiz, monkeypatch, capsys, campo):
    ruta = _oficial_val(tmp_path, raiz, monkeypatch)
    datos = _leer_json(ruta)
    fila = datos["filas"][0]
    v = fila[campo]
    # cambio de 5 % (o +1 trade): supera la tolerancia de 0,5 % y de n_trades
    fila[campo] = v + 1 if campo == "n_trades" else v + 0.05 + 0.05 * abs(v)
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    antes_oficial = ruta.read_bytes()
    antes_trials = (raiz / ".quantlab" / "trials.jsonl").read_bytes()

    assert _recalcular(tmp_path) == 5
    assert campo in capsys.readouterr().out
    assert ruta.read_bytes() == antes_oficial          # no sobrescribe nada
    assert not (tmp_path / "rec").exists()
    assert (raiz / ".quantlab" / "trials.jsonl").read_bytes() == antes_trials


def test_recalculo_sin_tickers_evaluables_no_registra(tmp_path, raiz, monkeypatch):
    _oficial_val(tmp_path, raiz, monkeypatch)
    _todo_falla(monkeypatch)
    assert _recalcular(tmp_path) == 3
    assert _n_trials(raiz) == 1                        # no consume ni registra nada
    assert not (tmp_path / "rec").exists()


def test_recalculo_exige_desbloqueo_config_raiz_y_no_is_ni_dry_run(tmp_path, raiz, monkeypatch):
    _oficial_val(tmp_path, raiz, monkeypatch)
    monkeypatch.setattr(run_caso, "_hay_desbloqueo", lambda particion, r: False)
    assert _recalcular(tmp_path) == 2
    monkeypatch.setattr(run_caso, "_hay_desbloqueo", lambda particion, r: True)
    (raiz / "reports" / "caso_is" / "config_congelada.json").unlink()
    assert _recalcular(tmp_path) == 2
    _congelar(raiz)
    assert _recalcular(tmp_path, 40, "--raiz", str(tmp_path / "otra")) == 2
    assert not (tmp_path / "rec").exists()

    assert run_caso.main(["--recalcular-sims", "--sims", "20", "--salida", str(tmp_path / "is"),
                          "--particion", "is", "--tickers", "SPY", "--estrategias", "E1"]) == 2
    assert run_caso.main(["--recalcular-sims", "--dry-run", "--sims", "20", "--salida", str(tmp_path / "dr"),
                          "--particion", "val", "--tickers", "SPY", "--estrategias", "E1"]) == 2
    assert not (tmp_path / "is").exists() and not (tmp_path / "dr").exists()


def test_diferencias_puntuales_tolerancia_y_filas():
    base = {"filas": [{"ticker": "SPY", "estrategia": "E1", "retorno_total": 1.0, "vol_anual": 0.2,
                       "max_dd": -0.3, "sharpe": 1.0, "n_trades": 10}],
            "agregado": {"E1": {"retorno_total": 1.0, "vol_anual": 0.2, "max_dd": -0.3, "sharpe": 1.0,
                                "n_trades": 10}}}
    nuevo = json.loads(json.dumps(base))
    nuevo["filas"][0]["retorno_total"] = 1.004              # 0,4 % < 0,5 %: tolerado
    assert run_caso._diferencias_puntuales(base, nuevo) == ([], 10)

    nuevo["filas"][0]["retorno_total"] = 1.006              # 0,6 %: diferencia
    diffs, _ = run_caso._diferencias_puntuales(base, nuevo)
    assert len(diffs) == 1 and "retorno_total" in diffs[0]

    nuevo = json.loads(json.dumps(base))
    nuevo["agregado"]["E1"]["n_trades"] = 11                # n_trades exacto
    assert any("n_trades" in d for d in run_caso._diferencias_puntuales(base, nuevo)[0])

    nuevo = json.loads(json.dumps(base))
    nuevo["filas"] = []                                     # fila que desaparece
    assert any("solo en previo" in d for d in run_caso._diferencias_puntuales(base, nuevo)[0])

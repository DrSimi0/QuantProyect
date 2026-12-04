"""Tests de scripts/run_v5.py. Sin red: las descargas de portfolio_v5 están bloqueadas.

Todo se escribe en tmp_path (raíz falsa y carpeta de exportación). Los tests no-dry-run usan
descargas falsas con datos sintéticos que llegan más allá del fin de la partición, para comprobar
que nada posterior llega a construir_cartera. Los N_BOOT se reducen para que vayan rápido.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO / "scripts"))

import run_v5  # noqa: E402
import run_caso  # noqa: E402
from quantlab import ledger  # noqa: E402
from src import portfolio_v5 as pv  # noqa: E402


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    def bloqueada(*args, **kwargs):
        raise AssertionError("descarga real bloqueada en tests")
    monkeypatch.setattr(pv, "descargar_universo", bloqueada)
    monkeypatch.setattr(pv, "descargar_irx", bloqueada)
    monkeypatch.setattr(pv, "cargar_miembros", bloqueada)
    monkeypatch.setattr(run_caso, "descargar", bloqueada)
    raiz = tmp_path / "raiz"
    (raiz / ".quantlab").mkdir(parents=True)
    monkeypatch.setattr(run_v5, "RAIZ_PROYECTO", raiz)
    monkeypatch.setattr(run_v5, "CARPETA_APP", tmp_path / "app_oficial")
    monkeypatch.setattr(run_v5, "N_BOOT", 50)


def _raiz(tmp_path: Path) -> Path:
    return tmp_path / "raiz"


def _desbloquear(particion: str, tmp_path: Path) -> None:
    (_raiz(tmp_path) / ".quantlab" / f"UNLOCK_{particion.upper()}").write_text("ok", encoding="utf-8")


def _descargas_falsas(monkeypatch, fin_datos="2025-12-31"):
    """Descargas que devuelven datos sintéticos hasta fin_datos (MÁS allá de la partición)."""
    precios, irx, miembros = run_v5._datos_sinteticos(pd.Timestamp(fin_datos))
    monkeypatch.setattr(pv, "cargar_miembros", lambda: miembros)
    monkeypatch.setattr(pv, "descargar_universo", lambda fecha_fin, miembros=None, **k: precios)
    monkeypatch.setattr(pv, "descargar_irx", lambda fecha_fin, **k: irx)
    return precios, irx


def test_dry_run_crea_archivos_y_resumen_corto(tmp_path):
    rc = run_v5.main(["--dry-run", "--sims", "20"])
    assert rc == 0
    salida = _raiz(tmp_path) / "reports" / "v5_is_dryrun"
    for nombre in ["resumen.json", "resumen.md", "nav.csv", "holdings.csv", "trades.csv"]:
        assert (salida / nombre).is_file(), nombre
    res = json.loads((salida / "resumen.json").read_text(encoding="utf-8"))
    assert res["dry_run"] is True
    assert res["k_dsr"] == 1
    assert res["metricas"]["V5"]["sharpe_rf0"] is not None
    assert "sharpe_rf_irx_medio" in res["metricas"]["V5"]
    assert res["veredicto"]["veredicto"] in {"ROBUSTA", "FRAGIL", "NO_CONCLUYENTE"}
    assert len((salida / "resumen.md").read_text(encoding="utf-8").splitlines()) <= 60
    nav = pd.read_csv(salida / "nav.csv", index_col=0, parse_dates=True)
    assert list(nav.columns) == ["V5", "SPY"]
    assert abs(nav["SPY"].iloc[0] - 1.0) < 1e-6          # SPY base 1


def test_dry_run_no_registra_ni_exporta(tmp_path, monkeypatch):
    def prohibido(**kwargs):
        raise AssertionError("log_trial no debe llamarse en dry-run")
    monkeypatch.setattr(ledger, "log_trial", prohibido)
    assert run_v5.main(["--dry-run", "--sims", "20", "--particion", "is"]) == 0
    assert not (_raiz(tmp_path) / ".quantlab" / "trials.jsonl").exists()
    assert not (tmp_path / "app_oficial").exists()


def test_val_rechazado_sin_desbloqueo(tmp_path, monkeypatch):
    llamado = []
    monkeypatch.setattr(pv, "construir_cartera", lambda *a, **k: llamado.append(1))
    assert run_v5.main(["--particion", "val", "--sims", "20"]) == 2
    assert llamado == []
    assert not (_raiz(tmp_path) / "reports" / "v5_val").exists()


def test_val_rechazado_fuera_de_raiz_real(tmp_path, monkeypatch):
    _desbloquear("val", tmp_path)                     # aunque esté desbloqueado
    otra = tmp_path / "otra"
    otra.mkdir()
    llamado = []
    monkeypatch.setattr(pv, "construir_cartera", lambda *a, **k: llamado.append(1))
    assert run_v5.main(["--particion", "val", "--sims", "20", "--raiz", str(otra)]) == 2
    assert llamado == []
    assert not (otra / "reports").exists()


def test_raiz_alternativa_solo_con_dry_run(tmp_path):
    otra = tmp_path / "otra"
    otra.mkdir()
    assert run_v5.main(["--sims", "20", "--raiz", str(otra)]) == 2
    assert not (otra / "reports").exists()


def test_val_rechazado_si_ya_hay_ensayo_v5_en_la_particion(tmp_path, monkeypatch):
    _desbloquear("val", tmp_path)
    ledger.log_trial(strategy="V5", params={}, metrics={}, partition="val", root=_raiz(tmp_path),
                     approved_by_user=True)
    llamado = []
    monkeypatch.setattr(pv, "construir_cartera", lambda *a, **k: llamado.append(1))
    assert run_v5.main(["--particion", "val", "--sims", "20"]) == 2
    assert llamado == []


def test_val_no_bloqueada_por_ensayos_e1_e4_de_la_misma_particion(tmp_path, monkeypatch):
    _descargas_falsas(monkeypatch)
    _desbloquear("val", tmp_path)
    for e in ("E1", "E2", "E3", "E4"):   # 44 ensayos de run_caso no cuentan para V5
        ledger.log_trial(strategy=e, params={}, metrics={}, partition="val", root=_raiz(tmp_path),
                         approved_by_user=True)
    assert run_v5.main(["--particion", "val", "--sims", "20"]) == 0
    lineas = ledger.read_jsonl(_raiz(tmp_path) / ".quantlab" / "trials.jsonl")
    assert [t["strategy"] for t in lineas].count("V5") == 1


def test_guardia_v5_ignora_registros_correction(tmp_path):
    _desbloquear("val", tmp_path)
    ledger.log_trial(strategy="V5", params={}, metrics={}, partition="val", root=_raiz(tmp_path),
                     approved_by_user=True)
    with (_raiz(tmp_path) / ".quantlab" / "trials.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "correction", "strategy": "V5", "partition": "val"}) + "\n")
    # hay un V5 real: sigue bloqueada; y sin el V5 real, la corrección sola no bloquea
    with pytest.raises(run_v5.RechazoError):
        run_v5._verificar_particion_v5("val", _raiz(tmp_path))
    (_raiz(tmp_path) / ".quantlab" / "trials.jsonl").write_text(
        json.dumps({"type": "correction", "strategy": "V5", "partition": "val"}) + "\n", encoding="utf-8")
    run_v5._verificar_particion_v5("val", _raiz(tmp_path))   # no lanza


def _precios_planos(desde: str, hasta: str):
    fechas = pd.bdate_range(desde, hasta)
    cols = pd.MultiIndex.from_product([["Close", "Volume"], ["SPY"]])
    return pd.DataFrame(1.0, index=fechas, columns=cols), pd.Series(2.0, index=fechas)


def test_cortar_avisa_datos_posteriores_antes_de_recortar(monkeypatch, capsys):
    monkeypatch.setattr(run_v5.pv, "VENTANA", 50)        # historia mínima pequeña para el test
    precios, irx = _precios_planos("2019-01-01", "2020-06-30")
    ini, fin = pd.Timestamp("2019-06-03"), pd.Timestamp("2019-12-31")
    p, i = run_v5._cortar(precios, irx, ini, fin)
    assert p.index.max() <= fin and i.index.max() <= fin  # se recorta
    salida = capsys.readouterr().out
    assert "AVISO" in salida and "precios" in salida and "^IRX" in salida
    assert "2019-12-31" in salida


def test_cortar_sin_datos_posteriores_no_avisa(monkeypatch, capsys):
    monkeypatch.setattr(run_v5.pv, "VENTANA", 50)
    precios, irx = _precios_planos("2019-01-01", "2019-12-31")
    run_v5._cortar(precios, irx, pd.Timestamp("2019-06-03"), pd.Timestamp("2019-12-31"))
    assert "AVISO" not in capsys.readouterr().out


def test_no_datos_posteriores_al_fin_y_exportacion_is(tmp_path, monkeypatch, capsys):
    _descargas_falsas(monkeypatch, fin_datos="2025-12-31")
    capturado = {}
    original = pv.construir_cartera

    def espia(ini, fin, **kwargs):
        capturado["precios_max"] = kwargs["precios"].index.max()
        capturado["irx_max"] = kwargs["irx"].index.max()
        capturado["ini"], capturado["fin"] = ini, fin
        return original(ini, fin, **kwargs)
    monkeypatch.setattr(pv, "construir_cartera", espia)

    assert run_v5.main(["--sims", "20"]) == 0
    assert "AVISO" in capsys.readouterr().out            # la descarga trajo datos > fin
    fin_is = pd.Timestamp("2019-12-31")
    assert capturado["precios_max"] <= fin_is
    assert capturado["irx_max"] <= fin_is
    assert capturado["ini"] == pd.Timestamp("2010-01-01") and capturado["fin"] == fin_is
    # IS real (no dry-run): registra una vez y exporta
    lineas = ledger.read_jsonl(_raiz(tmp_path) / ".quantlab" / "trials.jsonl")
    assert len(lineas) == 1
    assert lineas[0]["strategy"] == "V5" and lineas[0]["partition"] == "is"
    assert lineas[0]["params"]["top_n"] == 5 and lineas[0]["params"]["ventana"] == 1260
    assert "sr_per_period" in lineas[0]["metrics"]
    assert (tmp_path / "app_oficial" / "v5_is" / "resumen.json").is_file()


def test_is_no_vuelve_a_registrar_la_misma_configuracion(tmp_path, monkeypatch):
    _descargas_falsas(monkeypatch)
    assert run_v5.main(["--sims", "20"]) == 0
    assert run_v5.main(["--sims", "20"]) == 0
    assert len(ledger.read_jsonl(_raiz(tmp_path) / ".quantlab" / "trials.jsonl")) == 1
    res = json.loads((_raiz(tmp_path) / "reports" / "v5_is" / "resumen.json").read_text(encoding="utf-8"))
    assert res["ensayo_ya_registrado"] is True
    assert res["ensayos_registrados"] == 0


def test_val_con_desbloqueo_registra_y_exporta_una_vez(tmp_path, monkeypatch):
    _descargas_falsas(monkeypatch)
    _desbloquear("val", tmp_path)
    assert run_v5.main(["--particion", "val", "--sims", "20"]) == 0
    lineas = ledger.read_jsonl(_raiz(tmp_path) / ".quantlab" / "trials.jsonl")
    assert len(lineas) == 1 and lineas[0]["partition"] == "val"
    res = json.loads((_raiz(tmp_path) / "reports" / "v5_val" / "resumen.json").read_text(encoding="utf-8"))
    assert res["fecha_fin"] == "2022-12-31"
    # segunda ejecución de VAL: rechazada por un solo uso
    assert run_v5.main(["--particion", "val", "--sims", "20"]) == 2
    assert len(ledger.read_jsonl(_raiz(tmp_path) / ".quantlab" / "trials.jsonl")) == 1


CLAVES_V5_SPY = ["retorno_total", "vol_anual", "max_dd", "sharpe", "cagr", "sortino",
                 "n_trades", "win_rate", "exposicion", "profit_factor", "divisa"]


def test_resumen_v5_y_spy_tienen_las_mismas_metricas(tmp_path):
    assert run_v5.main(["--dry-run", "--sims", "20"]) == 0
    salida = _raiz(tmp_path) / "reports" / "v5_is_dryrun"
    res = json.loads((salida / "resumen.json").read_text(encoding="utf-8"))
    v5, spy = res["metricas"]["V5"], res["metricas"]["SPY"]
    for m in (v5, spy):
        assert set(CLAVES_V5_SPY) <= m.keys()
        assert m["divisa"] == "USD"
        assert m["sharpe"] == pytest.approx(m["sharpe_rf0"])
    # SPY B&H: un tramo, exposición total y win rate con la convención de backtester (retorno > 0)
    assert spy["n_trades"] == 1 and spy["exposicion"] == 1.0
    assert spy["win_rate"] == (1.0 if spy["retorno_total"] > 0 else 0.0)
    # V5: win rate y profit factor no definidos para cartera rebalanceada -> null, sin inventar
    assert v5["win_rate"] is None and v5["profit_factor"] is None
    assert 0.0 <= v5["exposicion"] <= 1.0
    nav = pd.read_csv(salida / "nav.csv", index_col=0, parse_dates=True)
    assert spy["retorno_total"] == pytest.approx(nav["SPY"].iloc[-1] - 1.0, abs=1e-4)
    texto = (salida / "resumen.md").read_text(encoding="utf-8")
    for fila in ["| Retorno total |", "| Max DD |", "| Win rate |", "| Profit factor |", "| Exposicion"]:
        assert fila in texto, fila
    assert "Divisa: USD" in texto


# ==========================================
# Cobertura de descarga: aborto sin registro (exit 4)
# ==========================================
def test_cobertura_baja_aborta_con_4_sin_registrar_ni_exportar(tmp_path, monkeypatch):
    precios, irx, miembros = run_v5._datos_sinteticos(pd.Timestamp("2025-12-31"))
    recortado = precios.loc[:, [c for c in precios.columns if c[1] in ("SPY", "SYN01", "SYN02")]]
    monkeypatch.setattr(pv, "cargar_miembros", lambda: miembros)
    monkeypatch.setattr(pv, "descargar_universo", lambda fecha_fin, miembros=None, **k: recortado)
    monkeypatch.setattr(pv, "descargar_irx", lambda fecha_fin, **k: irx)
    llamado, registrado = [], []
    monkeypatch.setattr(pv, "construir_cartera", lambda *a, **k: llamado.append(1))
    monkeypatch.setattr(ledger, "log_trial", lambda **kw: registrado.append(kw))

    assert run_v5.main(["--sims", "20"]) == 4             # 2 de 15 miembros: cobertura 13 %
    assert llamado == [] and registrado == []
    assert not (tmp_path / "app_oficial").exists()
    assert not (_raiz(tmp_path) / ".quantlab" / "trials.jsonl").exists()
    res = json.loads((_raiz(tmp_path) / "reports" / "v5_is" / "resumen.json").read_text(encoding="utf-8"))
    assert res["estado"] == "ABORTADO_DESCARGA_INCOMPLETA"
    assert res["descarga"]["cobertura"] < 0.85 and res["descarga"]["n_descargados"] == 2
    assert res["ensayos_registrados"] == 0
    assert "Descarga:" in (_raiz(tmp_path) / "reports" / "v5_is" / "resumen.md").read_text(encoding="utf-8")


def _descarga_con_diag(monkeypatch, quitar=(), sin_datos=()):
    """Universo sintético (15 miembros + SPY) sin las columnas de `quitar`; `sin_datos` va en el diagnóstico."""
    precios, irx, miembros = run_v5._datos_sinteticos(pd.Timestamp("2025-12-31"))
    precios = precios.loc[:, [c for c in precios.columns if c[1] not in quitar]]

    def universo(fecha_fin, miembros=None, diag=None, **k):
        if diag is not None:
            diag.update({"n_solicitados": 16, "sin_datos": list(sin_datos), "fallidos": [],
                         "tiempo_s": 0.0, "tiempo_agotado": False, "desde_cache": []})
        return precios
    monkeypatch.setattr(pv, "cargar_miembros", lambda: miembros)
    monkeypatch.setattr(pv, "descargar_universo", universo)
    monkeypatch.setattr(pv, "descargar_irx", lambda fecha_fin, **k: irx)


def test_fallidos_por_encima_del_5_por_ciento_aborta_con_4(tmp_path, monkeypatch):
    _descarga_con_diag(monkeypatch, quitar=("SYN15",))     # 1 de 15 fallido = 6.7 % > 5 %; efectiva 93 %
    llamado, registrado = [], []
    monkeypatch.setattr(pv, "construir_cartera", lambda *a, **k: llamado.append(1))
    monkeypatch.setattr(ledger, "log_trial", lambda **kw: registrado.append(kw))
    assert run_v5.main(["--sims", "20"]) == 4
    assert llamado == [] and registrado == []
    assert not (tmp_path / "app_oficial").exists()
    res = json.loads((_raiz(tmp_path) / "reports" / "v5_is" / "resumen.json").read_text(encoding="utf-8"))
    assert res["estado"] == "ABORTADO_DESCARGA_INCOMPLETA"
    assert res["descarga"]["n_fallidos"] == 1
    assert res["descarga"]["cobertura_efectiva"] == pytest.approx(14 / 15)
    assert any("fallidos" in m for m in res["motivos"])


def test_sin_datos_confirmados_no_abortan_y_se_listan_en_resumen(tmp_path, monkeypatch):
    deslistadas = ("SYN13", "SYN14", "SYN15")
    _descarga_con_diag(monkeypatch, quitar=deslistadas, sin_datos=deslistadas)
    assert run_v5.main(["--sims", "20"]) == 0               # 12 de 15 total, efectiva 100 %: no aborta
    carpeta = _raiz(tmp_path) / "reports" / "v5_is"
    res = json.loads((carpeta / "resumen.json").read_text(encoding="utf-8"))
    d = res["descarga"]
    assert d["cobertura_total"] == pytest.approx(12 / 15) and d["cobertura_efectiva"] == pytest.approx(1.0)
    assert d["sin_datos"] == list(deslistadas) and d["n_fallidos"] == 0
    texto = (carpeta / "resumen.md").read_text(encoding="utf-8")
    assert "cobertura total 80.0 %" in texto and "cobertura efectiva 100.0 %" in texto
    assert "Sin datos confirmados (3" in texto and "SYN13" in texto
    assert len(ledger.read_jsonl(_raiz(tmp_path) / ".quantlab" / "trials.jsonl")) == 1   # sí se registra


def test_cobertura_suficiente_incluye_diagnostico_en_resumen(tmp_path, monkeypatch):
    _descargas_falsas(monkeypatch)
    assert run_v5.main(["--sims", "20"]) == 0
    res = json.loads((_raiz(tmp_path) / "reports" / "v5_is" / "resumen.json").read_text(encoding="utf-8"))
    assert res["descarga"]["cobertura"] == 1.0 and res["descarga"]["n_sin_datos"] == 0
    assert res["descarga"]["spy_descargado"] is True and res["descarga"]["irx_descargado"] is True


def test_error_de_descarga_sale_con_4_sin_registro(tmp_path, monkeypatch):
    def roto(*a, **k):
        raise RuntimeError("fuente de miembros caída")
    monkeypatch.setattr(pv, "cargar_miembros", roto)
    registrado = []
    monkeypatch.setattr(ledger, "log_trial", lambda **kw: registrado.append(kw))
    assert run_v5.main(["--sims", "20"]) == 4
    assert registrado == [] and not (tmp_path / "app_oficial").exists()


def test_tiempo_max_se_pasa_a_la_descarga(tmp_path, monkeypatch):
    _descargas_falsas(monkeypatch)
    vistos = {}
    original = pv.descargar_universo

    def espia(fecha_fin, miembros=None, **k):
        vistos["tiempo_max_s"] = k.get("tiempo_max_s")
        return original(fecha_fin, miembros=miembros, **k)
    monkeypatch.setattr(pv, "descargar_universo", espia)
    assert run_v5.main(["--sims", "20", "--tiempo-max", "600"]) == 0
    assert vistos["tiempo_max_s"] == 600

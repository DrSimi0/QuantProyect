import numpy as np
import pandas as pd
import pytest

from src.config import MIN_BARS, SPLITS
from src.data import assert_dentro, recortar, splits_para, splits_para_detalle


def _df(inicio, n):
    idx = pd.bdate_range(inicio, periods=n)
    return pd.DataFrame({"Close": np.arange(1, n + 1, dtype=float)}, index=idx)


def test_splits_para_cubre_is_usa_splits_del_proyecto():
    sp = splits_para(_df("2008-01-01", 5000))
    assert sp["is"] == SPLITS["is"]


def test_serie_que_empieza_2010_01_04_no_cae_en_fallback():
    # Tolerancia de 7 días naturales: 2010-01-04 cubre IS
    det = splits_para_detalle(_df("2010-01-04", 3000))
    assert det["fallback"] is False
    assert det["particiones"] == {k: tuple(v) for k, v in SPLITS.items()}


def test_serie_que_empieza_fuera_de_tolerancia_si_cae_en_fallback():
    # 2010-01-11 está a 10 días de 2010-01-01: fuera de la tolerancia
    assert splits_para_detalle(_df("2010-01-11", 3000))["fallback"] is True


def test_fallback_df_que_llega_a_2024_is_termina_en_2019_y_fines_fijos():
    df = _df("2015-01-01", 2600)  # hasta ~2024-12
    assert df.index[-1] >= pd.Timestamp("2024-06-01")
    det = splits_para_detalle(df)
    sp = det["particiones"]
    assert det["fallback"] is True
    assert pd.Timestamp(sp["is"][1]) <= pd.Timestamp("2019-12-31")
    assert sp["is"][1] == SPLITS["is"][1]
    assert sp["val"] == SPLITS["val"]
    assert sp["oos"] == SPLITS["oos"]


def test_fallback_is_empieza_tras_250_barras_de_warmup():
    df = _df("2015-01-01", 2600)
    sp = splits_para(df)
    assert sp["is"][0] == df.index[MIN_BARS].strftime("%Y-%m-%d")


def test_insuficiente_si_is_tiene_menos_de_252_barras():
    # Historia que empieza en 2019: IS arranca tras 250 barras, casi sin barras en IS
    det = splits_para_detalle(_df("2019-01-01", 600))
    assert det["insuficiente"] is True
    assert det["barras_is"] < 252


def test_no_insuficiente_con_historia_suficiente():
    assert splits_para_detalle(_df("2015-01-01", 2600))["insuficiente"] is False


def test_assert_dentro_falla_si_hay_datos_posteriores_al_fin():
    df = _df("2015-01-01", 2000)  # llega a 2022
    with pytest.raises(AssertionError):
        assert_dentro(df, "is")


def test_assert_dentro_acepta_recorte_con_warmup_previo():
    df = _df("2008-01-01", 4500)
    recorte, _ = recortar(df, "is", warmup=250)
    assert_dentro(recorte, "is")  # no lanza
    assert recorte.index[-1] <= pd.Timestamp(SPLITS["is"][1])


def test_recortar_incluye_warmup_y_devuelve_inicio_real():
    # Historia desde 2008: hay más de 250 barras antes de 2010, así el warmup es completo
    df = _df("2008-01-01", 4500)
    recorte, inicio = recortar(df, "is", warmup=250)
    assert inicio >= pd.Timestamp(SPLITS["is"][0])
    pos_ini = df.index.get_loc(inicio)
    assert recorte.index[0] == df.index[pos_ini - 250]
    assert recorte.index[-1] <= pd.Timestamp(SPLITS["is"][1])


def test_recortar_con_fallback_no_supera_fines_de_particion():
    df = _df("2015-01-01", 2600)
    recorte, _ = recortar(df, "is", warmup=250)
    assert recorte.index[-1] <= pd.Timestamp("2019-12-31")

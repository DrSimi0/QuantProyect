"""Particiones IS / VAL / OOS, purga/embargo y ventanas walk-forward.

Reglas (ver core/knowledge/leyes-backtesting.md):
- Orden cronologico estricto: IS < VAL < OOS, sin solapes.
- VAL y OOS son de UN SOLO USO por configuracion congelada; OOS requiere aprobacion del usuario.
- Todo diseno/ajuste/optimizacion ocurre solo en IS.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np
import pandas as pd

PARTITIONS = ("is", "val", "oos")


class PartitionError(PermissionError):
    """Intento de usar una particion no autorizada."""


@dataclass(frozen=True)
class Splits:
    is_start: pd.Timestamp
    is_end: pd.Timestamp
    val_start: Optional[pd.Timestamp]
    val_end: Optional[pd.Timestamp]
    oos_start: Optional[pd.Timestamp]
    oos_end: Optional[pd.Timestamp]

    @classmethod
    def from_config(cls, cfg: Dict) -> "Splits":
        s = cfg.get("splits", {})

        def ts(part, key):
            v = (s.get(part) or {}).get(key)
            return pd.Timestamp(v) if v else None
        out = cls(ts("is", "start"), ts("is", "end"), ts("val", "start"), ts("val", "end"),
                  ts("oos", "start"), ts("oos", "end"))
        out.validate()
        return out

    def validate(self) -> None:
        if self.is_start is None or self.is_end is None:
            raise ValueError("splits.is.start/end son obligatorios")
        seq = [self.is_start, self.is_end, self.val_start, self.val_end, self.oos_start, self.oos_end]
        seq = [x for x in seq if x is not None]
        if any(b < a for a, b in zip(seq, seq[1:])):
            raise ValueError(f"particiones desordenadas o solapadas: {seq}")
        if self.val_start is not None and self.val_start <= self.is_end:
            raise ValueError("VAL debe empezar despues de que termine IS")
        if self.oos_start is not None and self.val_end is not None and self.oos_start <= self.val_end:
            raise ValueError("OOS debe empezar despues de que termine VAL")

    def bounds(self, part: str) -> Tuple[pd.Timestamp, pd.Timestamp]:
        part = part.lower()
        b = {"is": (self.is_start, self.is_end), "val": (self.val_start, self.val_end),
             "oos": (self.oos_start, self.oos_end)}[part]
        if b[0] is None:
            raise ValueError(f"particion {part} no definida en project.yaml")
        return b


def _index_dates(df: pd.DataFrame, date_col: Optional[str]) -> pd.DatetimeIndex:
    idx = pd.to_datetime(df[date_col]) if date_col else pd.to_datetime(df.index)
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_convert(None)
    return idx


def slice_partition(df: pd.DataFrame, splits: Splits, part: str = "is", date_col: Optional[str] = None,
                    approved: bool = False) -> pd.DataFrame:
    """Devuelve solo la particion pedida. VAL/OOS exigen approved=True (decision del usuario)."""
    if part.lower() not in PARTITIONS:
        raise ValueError(part)
    if part.lower() != "is" and not approved:
        raise PartitionError(f"Particion {part.upper()} sellada: requiere aprobacion explicita del usuario.")
    start, end = splits.bounds(part)
    d = _index_dates(df, date_col)
    end_incl = end + pd.Timedelta(days=1) if end == end.normalize() else end
    mask = (d >= start) & (d < end_incl)
    return df.loc[np.asarray(mask)]


def assert_within(df: pd.DataFrame, splits: Splits, part: str = "is", date_col: Optional[str] = None) -> None:
    """Falla si `df` tiene datos fuera de la particion (p.ej. fuga de OOS en un dataset IS)."""
    start, end = splits.bounds(part)
    d = _index_dates(df, date_col)
    end_incl = end + pd.Timedelta(days=1) if end == end.normalize() else end
    bad = (d < start) | (d >= end_incl)
    if bad.any():
        raise PartitionError(f"{int(bad.sum())} filas fuera de {part.upper()} [{start.date()} .. {end.date()}]: "
                             f"min={d.min()}, max={d.max()}")


def purged_kfold_indices(n: int, n_splits: int, label_horizon: int = 0, embargo: int = 0
                         ) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
    """K-fold temporal con purga (quita `label_horizon` barras antes del test) y embargo
    (quita `embargo` barras despues del test) del conjunto de entrenamiento."""
    folds = np.array_split(np.arange(n), n_splits)
    for test in folds:
        t0, t1 = test[0], test[-1]
        lo, hi = max(0, t0 - label_horizon), min(n, t1 + 1 + embargo)
        train = np.concatenate([np.arange(0, lo), np.arange(hi, n)])
        yield train, test


def walk_forward_windows(index: pd.DatetimeIndex, train: str = "3Y", test: str = "1Y",
                         anchored: bool = False, step: Optional[str] = None
                         ) -> List[Dict[str, pd.Timestamp]]:
    """Ventanas walk-forward por calendario. train/test/step en offsets pandas ('3Y', '6M', ...)."""
    idx = pd.DatetimeIndex(index).sort_values()
    start, last = idx[0], idx[-1]
    tr, te = _offset(train), _offset(test)
    stp = _offset(step) if step else te
    out = []
    train_start, train_end = start, start + tr
    while train_end < last:
        test_end = min(train_end + te, last + pd.Timedelta(days=1))
        out.append({"train_start": train_start, "train_end": train_end, "test_start": train_end, "test_end": test_end})
        train_end = train_end + stp
        if not anchored:
            train_start = train_start + stp
    return out


def _offset(off: str) -> pd.DateOffset:
    """'3Y' -> 3 anos, '6M' -> 6 meses, '10D' -> 10 dias, '2W' -> 2 semanas."""
    off = off.strip().upper()
    n, unit = int(off[:-1]), off[-1]
    kw = {"Y": "years", "M": "months", "W": "weeks", "D": "days"}.get(unit)
    if kw is None:
        raise ValueError(f"offset no soportado: {off} (usa Y, M, W o D)")
    return pd.DateOffset(**{kw: n})

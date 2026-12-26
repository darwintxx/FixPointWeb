"""Lapisan model OOP FixPoint."""
from .pelanggan import Pelanggan
from .perangkat import Perangkat
from .teknisi import Teknisi
from .sparepart import Sparepart
from .transaksi import TransaksiServis
from .pengguna import Pengguna

__all__ = [
    "Pelanggan", "Perangkat", "Teknisi",
    "Sparepart", "TransaksiServis", "Pengguna"
]

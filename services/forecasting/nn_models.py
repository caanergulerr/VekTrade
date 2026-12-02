"""PyTorch model mimarileri: LSTM, GRU ve GCN-BiLSTM hibrit modeli.

GCN-BiLSTM (makaledeki yaklaşımın uygulaması):
  1. Her zaman penceresi bir graf olarak modellenir: düğümler = zaman adımları,
     düğüm özellikleri = o adımdaki fiyat/indikatör/duygu vektörü.
  2. Komşuluk matrisi iki kenar türünün birleşimidir:
       - zamansal kenarlar (|i-j| <= k), yerel dinamikleri taşır;
       - benzerlik kenarları (kosinüs benzerliği > eşik), pencere içindeki benzer piyasa
         rejimlerini (uzak ama benzer anları) birbirine bağlar.
     Â = D^-1/2 A D^-1/2 ile normalize edilir.
  3. İki katmanlı GCN ile düğüm gömmeleri çıkarılır (+ residual),
  4. gömme dizisi BiLSTM'den geçirilir, son adım + dikkat (attention) havuzlaması ile
     bir sonraki adımın log getirisi regresyonla tahmin edilir.

torch_geometric bağımlılığı olmadan, yoğun (dense) batch'li komşuluk matrisiyle yazılmıştır;
pencere boyu (~30 düğüm) küçük olduğundan bu en verimli yoldur.
"""
from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn


class RNNRegressor(nn.Module):
    def __init__(self, n_features: int, hidden: int = 64, layers: int = 2, dropout: float = 0.1, cell: str = "lstm"):
        super().__init__()
        rnn_cls = nn.LSTM if cell == "lstm" else nn.GRU
        self.rnn = rnn_cls(n_features, hidden, layers, batch_first=True, dropout=dropout if layers > 1 else 0.0)
        self.head = nn.Sequential(nn.Linear(hidden, hidden // 2), nn.ReLU(), nn.Linear(hidden // 2, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.rnn(x)
        return self.head(out[:, -1]).squeeze(-1)


def window_adjacency(x: torch.Tensor, k: int = 2, sim_threshold: float = 0.5) -> torch.Tensor:
    """x: [B, W, F] -> normalize komşuluk Â: [B, W, W]"""
    b, w, _ = x.shape
    idx = torch.arange(w, device=x.device)
    temporal = ((idx[None, :] - idx[:, None]).abs() <= k).float()  # öz-döngüler dahil
    xn = F.normalize(x, dim=-1)
    sim = xn @ xn.transpose(1, 2)
    sim_edges = torch.where(sim > sim_threshold, sim, torch.zeros_like(sim))
    a = torch.maximum(temporal.expand(b, -1, -1), sim_edges)
    d = a.sum(-1).clamp(min=1e-6).pow(-0.5)
    return d[:, :, None] * a * d[:, None, :]


class GraphConv(nn.Module):
    def __init__(self, in_dim: int, out_dim: int):
        super().__init__()
        self.lin = nn.Linear(in_dim, out_dim)

    def forward(self, x: torch.Tensor, a: torch.Tensor) -> torch.Tensor:
        return a @ self.lin(x)


class GCNBiLSTM(nn.Module):
    def __init__(self, n_features: int, gcn_hidden: int = 32, lstm_hidden: int = 64, k: int = 2,
                 sim_threshold: float = 0.5, dropout: float = 0.1):
        super().__init__()
        self.k, self.sim_threshold = k, sim_threshold
        self.gc1 = GraphConv(n_features, gcn_hidden)
        self.gc2 = GraphConv(gcn_hidden, gcn_hidden)
        self.skip = nn.Linear(n_features, gcn_hidden)
        self.dropout = nn.Dropout(dropout)
        self.bilstm = nn.LSTM(gcn_hidden, lstm_hidden, batch_first=True, bidirectional=True)
        self.attn = nn.Linear(2 * lstm_hidden, 1)
        self.head = nn.Sequential(nn.Linear(4 * lstm_hidden, lstm_hidden), nn.ReLU(), nn.Dropout(dropout),
                                  nn.Linear(lstm_hidden, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        a = window_adjacency(x, self.k, self.sim_threshold)
        h = F.relu(self.gc1(x, a))
        h = self.dropout(h)
        h = F.relu(self.gc2(h, a)) + self.skip(x)
        out, _ = self.bilstm(h)
        weights = torch.softmax(self.attn(out), dim=1)
        pooled = (weights * out).sum(dim=1)
        return self.head(torch.cat([out[:, -1], pooled], dim=-1)).squeeze(-1)

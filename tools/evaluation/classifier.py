"""Which natural category a measurement belongs to.

A linear discriminant with equal priors: each category has the mean of its natural
tokens, and all share one covariance, the natural spread within a category.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

Vector = list[float]


def _cholesky(m: list[Vector]) -> list[Vector]:
    n = len(m)
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            rest = m[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            lower[i][j] = math.sqrt(rest) if i == j else rest / lower[j][j]
    return lower


@dataclass(frozen=True)
class Classifier:
    means: dict[str, Vector]
    #: Cholesky factor of the shared covariance
    factor: list[Vector]
    #: 95th percentile of the distance of a natural token to its own category
    limit: float

    @classmethod
    def fit(cls, tokens: list[tuple[str, Vector]]) -> Classifier:
        groups: dict[str, list[Vector]] = defaultdict(list)
        for name, x in tokens:
            groups[name].append(x)
        size = len(tokens[0][1])
        means = {name: [sum(c) / len(c) for c in zip(*xs, strict=True)]
                 for name, xs in groups.items()}
        # Each category counts the same, whatever its number of tokens.
        covariance = [[0.0] * size for _ in range(size)]
        for name, xs in groups.items():
            weight = 1 / ((len(xs) - 1) * len(groups))
            for x in xs:
                d = [a - b for a, b in zip(x, means[name], strict=True)]
                for i in range(size):
                    for j in range(i + 1):
                        covariance[i][j] += weight * d[i] * d[j]
        for i in range(size):
            for j in range(i):
                covariance[j][i] = covariance[i][j]
        model = cls(means, _cholesky(covariance), 0.0)
        own = sorted(model.distance(x, name) for name, x in tokens)
        return cls(means, model.factor, own[int(0.95 * len(own))])

    def separation(self, a: Vector, b: Vector) -> float:
        """Distance between two measurements in natural standard deviations (d')."""
        solved: Vector = []
        for i, row in enumerate(self.factor):
            rest = a[i] - b[i] - sum(row[k] * solved[k] for k in range(i))
            solved.append(rest / row[i])
        return math.sqrt(sum(v * v for v in solved))

    def distance(self, x: Vector, name: str) -> float:
        return self.separation(x, self.means[name])

    def classify(self, x: Vector) -> str:
        return min(self.means, key=lambda name: self.distance(x, name))

    def is_natural(self, x: Vector, name: str) -> bool:
        """Whether `x` is as close to a category as 95% of its natural tokens."""
        return self.distance(x, name) <= self.limit


def wilson(hits: int, total: int) -> tuple[float, float]:
    """The 95% confidence interval of a proportion (Wilson score)."""
    z = 1.959964
    p = hits / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (centre - margin) / scale), min(1.0, (centre + margin) / scale)

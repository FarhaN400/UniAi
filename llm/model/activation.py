import math

from torch import nn


class GELU(nn.Module):
    """Smooth nonlinear gate using the book's tanh approximation."""
    def forward(self, x):
        argument = math.sqrt(2 / math.pi) * (x + 0.044715 * x.pow(3))
        return 0.5 * x * (1 + argument.tanh())

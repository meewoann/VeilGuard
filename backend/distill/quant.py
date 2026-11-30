"""The 4-bit format the browser runs (MatMulNBits: symmetric around 8, one scale per 32 weights), used identically while training
(fake quantization) and when writing the ONNX file."""
import torch

BLOCK = 32


def quantize(w: torch.Tensor, search: int = 12):
    """(rows, cols) -> codes 0..15 (rows, blocks, 32) and scales (rows, blocks). Per block, the scale with the least squared error among
    a few shrunk versions of the largest weight, both signs (the 4-bit range is -8..7, so the sign decides which side gets 8)."""
    rows, cols = w.shape
    b = w.float().reshape(rows, cols // BLOCK, BLOCK)
    big = b.gather(-1, b.abs().argmax(-1, keepdim=True)).squeeze(-1)  # the largest weight, signed
    best_err, best = None, None
    for k in range(search):
        shrink = 1 - .035 * k
        s = (big * shrink / -8)
        s = torch.where(s == 0, torch.ones_like(s), s)
        q = torch.clamp(torch.round(b / s.unsqueeze(-1)), -8, 7)
        err = ((q * s.unsqueeze(-1) - b) ** 2).sum(-1)
        if best_err is None: best_err, best = err, s
        else:
            better = err < best_err
            best_err, best = torch.where(better, err, best_err), torch.where(better, s, best)
    q = torch.clamp(torch.round(b / best.unsqueeze(-1)), -8, 7)
    return (q + 8).to(torch.uint8), best


def dequantize(codes, scale):
    return ((codes.float() - 8) * scale.unsqueeze(-1)).reshape(codes.shape[0], -1)


def fake(w: torch.Tensor, search: int = 12) -> torch.Tensor:
    return dequantize(*quantize(w, search)).to(w.dtype)

"""Radix-2 FFT and Hann window in pure Python (imports only math)."""
import math


def hann(n):
    """Return the Hann window w[k] = 0.5 - 0.5 cos(2 pi k / n)."""
    return [0.5 - 0.5 * math.cos(2 * math.pi * k / n) for k in range(n)]


def fft(re, im):
    """Transform re and im in place. The length must be a power of two."""
    n = len(re)
    # Put the samples in bit-reversed order.
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            re[i], re[j] = re[j], re[i]
            im[i], im[j] = im[j], im[i]
    size = 2
    while size <= n:
        half = size // 2
        step = -2 * math.pi / size
        for k in range(half):
            wr = math.cos(step * k)
            wi = math.sin(step * k)
            for a in range(k, n, size):
                b = a + half
                tr = wr * re[b] - wi * im[b]
                ti = wr * im[b] + wi * re[b]
                re[b] = re[a] - tr
                im[b] = im[a] - ti
                re[a] += tr
                im[a] += ti
        size *= 2

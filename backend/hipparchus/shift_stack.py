"""ADV-17 shift-and-stack slice (KBMOD-style, Whidden et al. 2019). EXPERIMENTAL, simulation only.

We measure the depth gain of a velocity-grid stack over single-visit detection on
synthetic Gaussian-noise frames with an injected moving Gaussian source. No real
data, no calibrated significance: the gain is a simulated SNR ratio.
"""
from __future__ import annotations

import numpy as np


def inject_mover(frames, times, x0, y0, vx, vy, flux, sigma_psf=1.2):
    """We add a Gaussian-PSF source moving linearly (pixels per time unit) to each frame in place."""
    ny, nx = frames[0].shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    norm = flux / (2 * np.pi * sigma_psf ** 2)
    for f, t in zip(frames, times):
        cx, cy = x0 + vx * t, y0 + vy * t
        f += norm * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * sigma_psf ** 2))
    return frames


# Shift an image by whole pixels, filling the uncovered edge with zeros.
def _shift_int(img, dx, dy):
    # We use integer shifts with zero fill so the noise statistics of the stack stay simple.
    out = np.zeros_like(img)
    ny, nx = img.shape
    xs, xe = max(0, dx), min(nx, nx + dx)
    ys, ye = max(0, dy), min(ny, ny + dy)
    out[ys:ye, xs:xe] = img[ys - dy:ye - dy, xs - dx:xe - dx]
    return out


def shift_and_stack(frames, times, vx, vy):
    """We undo the trial motion in every frame and co-add; returns the summed image."""
    return sum(_shift_int(f, -int(round(vx * t)), -int(round(vy * t))) for f, t in zip(frames, times))


def best_stack_snr(frames, times, velocities, noise_sigma, sigma_psf=1.2):
    """We scan the velocity grid and return (peak SNR, velocity, pixel) of the best stack.

    SNR is the PSF-matched peak: pixel sum of the 3x3 core over its noise,
    N frames adding noise in quadrature.
    """
    n = len(frames)
    best = (-np.inf, None, None)
    for vx, vy in velocities:
        s = shift_and_stack(frames, times, vx, vy)
        # We smooth with a 3x3 box as a cheap matched filter for a ~1 px PSF core.
        k = sum(_shift_int(s, a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))
        snr = k / (noise_sigma * np.sqrt(n) * 3.0)
        iy, ix = np.unravel_index(np.argmax(snr), snr.shape)
        if snr[iy, ix] > best[0]:
            best = (float(snr[iy, ix]), (vx, vy), (int(ix), int(iy)))
    return best


def depth_gain(n_frames=12, size=48, flux=30.0, noise_sigma=1.0, seed=0, vmax=2):
    """We compare the best single-frame peak SNR with the best stacked SNR for one injected mover.

    Caveat: single_peak_snr is the brightest pixel of any frame, which noise alone can
    reach near 4 sigma, and stack_snr uses a 3x3 matched sum, so gain is an indicative
    simulated ratio, not a calibrated depth gain.
    """
    rng = np.random.default_rng(seed)
    times = np.arange(n_frames, dtype=float)
    frames = [rng.normal(0, noise_sigma, (size, size)) for _ in range(n_frames)]
    vx, vy = 1.0, 0.0
    inject_mover(frames, times, 8.0, 24.0, vx, vy, flux)
    single = max(
        float((_shift_int(f, 0, 0)).max()) / noise_sigma for f in frames
    )
    grid = [(a, b) for a in range(-vmax, vmax + 1) for b in range(-vmax, vmax + 1)]
    stacked, v, _ = best_stack_snr(frames, times, grid, noise_sigma)
    return {"single_peak_snr": single, "stack_snr": stacked, "recovered_velocity": v,
            "true_velocity": (vx, vy), "gain": stacked / single, "n_frames": n_frames,
            "label": "EXPERIMENTAL_SIMULATION"}

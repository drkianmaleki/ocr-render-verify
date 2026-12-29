"""
nelder_mead.py
==============
Pure Python implementation of the Nelder-Mead simplex optimisation algorithm.

No dependencies beyond numpy. Drop-in replacement for:
    scipy.optimize.minimize(f, x0, method='Nelder-Mead')

Reference
---------
Nelder, J.A. and Mead, R. (1965). A simplex method for function minimisation.
The Computer Journal, 7(4), 308-313.

Usage
-----
    from ocr_render_verify.reconstruction.optimizer import minimize

    result = minimize(f, x0, xatol=0.3, fatol=0.5, maxiter=10000)
    result.x    # optimal parameters
    result.fun  # optimal function value
    result.nit  # number of iterations
    result.success  # True if converged
"""

from __future__ import annotations
from typing import Callable, List, Optional
import numpy as np


class OptimiseResult:
    """Mirrors the relevant fields of scipy.optimize.OptimizeResult."""
    def __init__(self, x, fun, nit, success, message):
        self.x       = x
        self.fun     = fun
        self.nit     = nit
        self.success = success
        self.message = message

    def __repr__(self):
        return (f"OptimiseResult(fun={self.fun:.4f}, nit={self.nit}, "
                f"success={self.success})")


def minimize(f:       Callable,
             x0:      List[float],
             xatol:   float = 1e-4,
             fatol:   float = 1e-4,
             maxiter: int   = 10000,
             adaptive: bool = True) -> OptimiseResult:
    """
    Minimise a scalar function using the Nelder-Mead simplex algorithm.

    Parameters
    ----------
    f        : objective function, takes 1-D array, returns scalar
    x0       : initial parameter vector
    xatol    : convergence tolerance on parameter values
    fatol    : convergence tolerance on function value
    maxiter  : maximum number of iterations
    adaptive : if True, scale coefficients to problem dimension (recommended)

    Returns
    -------
    OptimiseResult with fields: x, fun, nit, success, message
    """
    x0 = np.asarray(x0, dtype=float)
    N  = len(x0)

    # ── Nelder-Mead coefficients ────────────────────────────────────────
    # Adaptive versions (Gao & Han 2012) scale with problem dimension
    if adaptive and N > 1:
        rho   = 1.0                    # reflection
        chi   = 1.0 + 2.0 / N          # expansion
        psi   = 0.75 - 1.0 / (2 * N)  # contraction
        sigma = 1.0 - 1.0 / N          # shrink
    else:
        rho   = 1.0
        chi   = 2.0
        psi   = 0.5
        sigma = 0.5

    # ── Build initial simplex ────────────────────────────────────────────
    # N+1 vertices: x0 plus N perturbed versions
    sim = np.zeros((N + 1, N))
    sim[0] = x0.copy()
    for k in range(N):
        y = x0.copy()
        step = 0.05 * abs(y[k]) if y[k] != 0 else 0.00025
        y[k] += step
        sim[k + 1] = y

    # Evaluate at all vertices
    fsim = np.array([f(sim[k]) for k in range(N + 1)])

    # Sort: best (lowest) first
    idx  = np.argsort(fsim)
    sim  = sim[idx]
    fsim = fsim[idx]

    nit = 0

    while nit < maxiter:
        nit += 1

        # ── Convergence check ─────────────────────────────────────────
        # Both parameter space and function value must be small enough
        x_spread = np.max(np.abs(sim[1:] - sim[0]))
        f_spread = np.max(np.abs(fsim[1:] - fsim[0]))
        if x_spread <= xatol and f_spread <= fatol:
            break

        # ── Centroid of all vertices except the worst ─────────────────
        xbar = sim[:-1].mean(axis=0)

        # ── Reflection ───────────────────────────────────────────────
        xr  = xbar + rho * (xbar - sim[-1])
        fxr = f(xr)

        if fxr < fsim[0]:
            # Reflection is the new best → try expansion
            xe  = xbar + rho * chi * (xbar - sim[-1])
            fxe = f(xe)
            if fxe < fxr:
                sim[-1]  = xe
                fsim[-1] = fxe
            else:
                sim[-1]  = xr
                fsim[-1] = fxr

        elif fxr < fsim[-2]:
            # Reflection is better than second-worst → accept
            sim[-1]  = xr
            fsim[-1] = fxr

        else:
            # Reflection is not good enough → contraction
            if fxr < fsim[-1]:
                # Outside contraction
                xc  = xbar + psi * rho * (xbar - sim[-1])
                fxc = f(xc)
                if fxc <= fxr:
                    sim[-1]  = xc
                    fsim[-1] = fxc
                else:
                    # Shrink
                    sim[1:]  = sim[0] + sigma * (sim[1:] - sim[0])
                    fsim[1:] = np.array([f(sim[k]) for k in range(1, N + 1)])
            else:
                # Inside contraction
                xcc  = xbar - psi * (xbar - sim[-1])
                fxcc = f(xcc)
                if fxcc < fsim[-1]:
                    sim[-1]  = xcc
                    fsim[-1] = fxcc
                else:
                    # Shrink
                    sim[1:]  = sim[0] + sigma * (sim[1:] - sim[0])
                    fsim[1:] = np.array([f(sim[k]) for k in range(1, N + 1)])

        # ── Re-sort ───────────────────────────────────────────────────
        idx  = np.argsort(fsim)
        sim  = sim[idx]
        fsim = fsim[idx]

    converged = nit < maxiter
    return OptimiseResult(
        x       = sim[0].copy(),
        fun     = float(fsim[0]),
        nit     = nit,
        success = converged,
        message = ('Optimisation converged.' if converged
                   else f'Maximum iterations ({maxiter}) reached.'),
    )

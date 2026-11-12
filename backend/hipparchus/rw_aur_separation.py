"""The RW Aur A-B separation, computed once from the two Gaia DR3 catalogue positions (epoch 2016.0) that backend/scripts/reproduce_epsf.py already lists (no download).
Every text that states the separation says SEPARATION_TEXT."""
import math

A = (76.95608119553, 30.40120458910)   # Gaia DR3 156430822114424576
B = (76.95654431103, 30.40131614989)   # Gaia DR3 156430817820015232


# Angular separation of A and B in arcseconds.
def separation_arcsec():
    dra = (B[0] - A[0]) * math.cos(math.radians((A[1] + B[1]) / 2)) * 3600
    return math.hypot(dra, (B[1] - A[1]) * 3600)


SEPARATION_TEXT = f"about {separation_arcsec():.2f}″ (from Gaia DR3 positions)"

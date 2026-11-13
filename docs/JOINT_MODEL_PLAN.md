# Plan: a joint model of all epochs beside the refusal rule

**Status: PLAN ONLY. Nothing here has been run, and no number in the project depends on it. The refusal rule, the 5 sigma rule and the stored evidence stay as they are; this would sit beside them as an EXPERIMENTAL second view.**

## The problem

The pair check refuses a pair whose two wavelengths differ by more than half the channel width, because a change in brightness could then just be the star's spectrum. For RW Aur that leaves 8 of 1,540 pairs. The other epochs are not used at all, although each is a measurement of the same star at a known wavelength and time.

## The idea

Model every stored epoch of one target and one detector at once. If the spectrum of the star keeps its shape while its brightness changes, then the flux measured in epoch i is

F_i = S(λ_i) · g(t_i) + noise_i,

where S(λ) is one spectrum shared by all epochs and g(t) is a brightness factor that depends on time only (a separable model, F(λ,t) = S(λ) g(t)). Fixing g at the first epoch to 1 removes the scale degeneracy. S is a smooth curve (a low-order spline) and g a piecewise-smooth function of time. The fit uses all usable epochs, weights each by its own flux error, and returns g(t) with its covariance. This answers "how much did the star change?" without needing two exposures at the same wavelength.

## Why it can work, and where it cannot

- It needs epochs at overlapping wavelengths at different times, so that S and g can be told apart. The linear variable filters put the star at a different wavelength in every visit, so the overlap is partial and has to be counted first.
- It assumes the spectrum keeps its shape. RW Aur is an accreting, spotted star, so its colour may change with its brightness; then the model is wrong, and the residuals by wavelength and time are the test of that, reported with the result.
- A close binary (RW Aur A and B) is one source here, as in the pair check.

## Validation, fixed in advance

1. **Injected signal.** Multiply the stored fluxes of real epochs by a known g(t) (a step of 10%, 30% and 100%, and a ramp), add nothing else, and recover g. The method counts as working only if the recovered change is within its own 1 sigma interval of the injected one in at least 90% of the injections of each size, and the interval is not wider than half the injected change at 30%.
2. **Null.** With g = 1 injected, the fitted change must be consistent with zero (|change| below 3 sigma) in every trial.
3. **Real data.** On RW Aur the joint fit is compared with the pair-check result (×2.56 at 0.76 µm, and the ASAS-SN direction): it counts as consistent if it has the same sign. A difference in size is reported, not tuned away.
4. **No change to the rules.** The result is written beside the pair check and labelled EXPERIMENTAL; the 5 sigma rule and every stored file stay unchanged.

## Cost

Offline, on the stored cutouts only. No download.

## Limits already known

- The calibration floor rests on N=6 control ratios and is poorly constrained, so the errors of the fit are statistical only until that is better known.
- With no calibrated zero point there is no absolute scale; g(t) is relative.
- Separability is an assumption, not a result.

## WAITING FOR OWNER

Decide whether to run this offline after the other items, or leave it as a plan.

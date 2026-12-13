# Computational Cloning Designer (CCD) Test Suite

## Marker Harness (`marker/check_bte401_marker.py`)

The expected result of the BTE401 marker harness is **20 PASS / 1 FAIL / 2 FLAG**.

It is a dual fixture: a correct implementation must pass the insert-side checks
and must fail or flag the vector-side ones. **A clean pass is a regression, not success.**

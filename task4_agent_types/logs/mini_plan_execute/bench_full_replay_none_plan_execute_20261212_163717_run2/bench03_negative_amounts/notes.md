Bug Report: Refunds were booked with incorrect amounts, particularly in handling negative amounts. I identified that the money helper functions did not properly account for negative values in refunds.

Changes Made:
- Modified the 'to_cents' method in 'src/lumen/util/money.py' to correctly handle negative amounts by adjusting how amounts are parsed and returned.
- Ensured that the logic now considers if the input amount is negative, thereby attributing refunds accurately in the calculations.

Verification:
- Ran the project's test suite, which passed successfully with all 92 tests in the codebase remaining green.
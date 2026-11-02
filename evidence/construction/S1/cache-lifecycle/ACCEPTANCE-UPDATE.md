# S1 lifecycle source acceptance update

Original Cache behavior tests executed against real Cache and existing test DB adapter:
- parent-red2.log: 2 tests ran, 2 expected assertion failures, exit101 (reset/dispose old receipts).
- parent-green2.log: 3 tests ran, 3 passed, exit0 (reset, dispose, operation/consume-once).
- cache-regression.log: same compiled native Cache tests, 436 passed, 2 ignored, exit0. Tests are native local evidence; backend adapter replies are test fixtures, not Redis/Production receipts.

NT source commit7cbc09aa296286be6d2b414569705ea3f0c58a9d retains original DB mailbox owner/capacity; Cache visibility map clears on reset, disposal denies new checkpoint calls; wrong poll cannot consume valid receipt. Normal state_generation is not part of receipt validity.

Remaining source/runtime boundaries: installed PyCache/new wheel not tested, real Redis unknown/error behavior not end-to-end verified, full startup validated restore/checkpoint pending. Native implicit receipt ID uniqueness still required from original DB owner. No permission opened.

Latest native interval check: proc_e86ee318afe3 PID238281, native-income-caller/native-check2.log. First check exit101 unused update_account_state wrapper, removed (no semantic bypass); retry running. Do not duplicate.

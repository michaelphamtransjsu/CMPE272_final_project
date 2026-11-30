# Test results

## Verified in the generation environment
`npm test` (Node v22.16.0): 6 passed, 0 failed.
- Empty arrays and null numeric metrics.
- Five test states, unique run IDs and filtering.
- Failed-run history, chronological sorting, error code and active alert.
- Outage preserves last valid data/timestamp; recovery clears error.
- Invalid response envelopes rejected.
- Mock analytics consistent with accepted history.

## Pending verification
- `npm install` could not reach registry.npmjs.org (DNS EAI_AGAIN) in the generation environment; therefore `npm run build` and browser UI checks have not been executed.
- All five end-to-end scenarios require the actual API and upstream services.
- Screenshots are pending actual browser execution.

| Check | Result | Evidence |
|---|---|---|
| Production build | Pending | — |
| Browser: normal/failed run | Pending | — |
| Browser: empty lists | Pending | — |
| Browser: temporary outage/recovery | Pending | — |
| Integrated: normal | Pending | — |
| Integrated: failure | Pending | — |
| Integrated: stall/recovery | Pending | — |
| Integrated: duplicate/older | Pending | — |
| Integrated: malformed JSON | Pending | — |

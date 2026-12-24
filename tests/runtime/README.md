# C2 independent runtime QA

Run from any directory:

```sh
python tests/runtime/check_runtime.py --root /path/to/staging-repository
```

The runner copies only semantic.py and research/model-eval into a fresh temporary directory. It checks pinned 39 public definitions survive, no duplicate top-level definitions, byte-identical --check/--output, two default builds identical to shipped code and each other. No write to tested checkout. It then imports the rebuilt copy (not the original), freezes UTC clock and blocks urllib network requests as a second guard around fake transports. --budget-only deliberately tests unbuilt shipped code, and is not full build acceptance.

Coverage: rolling 24h across UTC midnight, inclusive cutoff, old-start but late-finished cost, all five route tables including dormant forum_shadow accounting, sticky old pending/unknown/overrun cross-route blocking, aggregate cap, actual simulated production overrun, ambiguous/timeout no retry, reentrant cross-route reservation while pending and release on settlement, verify stage blocked and then permitted when uncertainty resolves. Tests active runtime transports (production cheap/verify, story benchmark, story shadow, forum benchmark) using only fake transports and private SQLite fixtures. No installed VPS service, actual providers, models, keys, real records, or production database. forum_shadow has reserved accounting table but no callable route in current runtime, so no claimed test of its non-existent caller.

Observed staging result: 39 definitions, rebuilt SHA256 20d3b5285f5ebbe6ec0a59e40b9500ba59471681a493f706443464a9052c354c; 9/9 budget checks; actual cost $0. It does not measure performance or verify deployment, and does not prove a real provider's actual charge.

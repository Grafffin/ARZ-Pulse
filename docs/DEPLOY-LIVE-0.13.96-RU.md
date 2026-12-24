# 0.13.96 — deployment

24.12.2026 10:01–10:07 UTC+4. Code bd6d42bc243d0c56145e79eb15b4e8b9b87af5fa; offline normalization research separately 90a77d18b94d316a466474b16620adb4b4c7e53c, not deployed. 18/18 implementation tests; offline normalization 13/18 gold representable, 12/18 gold permitted by local guard (coverage, not model accuracy). $0 tests.

ADMIN2 offline briefly, reconnected, verified package SHA and exact previous release. Helper: DEPLOYED, active, panel 401, backup release-2olar26x, free bytes 16813453312. App 20f2d92f4e53ff91c127455de9a048c78f9a11303b590185229eb290dbbc69e6; semantic f523378ea0513fa53b6c6cc1f3069705f9fbec38709b309dfadc490e4dc8a886. Panel .95 unchanged.

Model benchmark result is **not verified yet**: ADMIN2 local health forward had dropped during connection interruption; briefly restored listener on loopback but connection reset and ADMIN2 exec disconnected. No retry of paid benchmark outside service; exactly one bounded attempt is managed by worker. Next check when ADMIN2 is available; do not re-deploy. Use the previously authorized constrained helper and local read-only health route; no new credentials. Actual model cost/score pending. Continue offline work when computer unavailable.

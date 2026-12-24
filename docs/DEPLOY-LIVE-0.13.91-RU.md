# 0.13.90–91 — actual comparative model test and passive guard
24.12.2026 09:25–09:36 UTC+04. 0.13.90 code b7cfafbbaee50615839a57a36c107cf699b53cbb, deploy active/401 backup release-5d6vdy9k; .91 code 7a3b29a97b3ca3af59fcb9e768fff40b6d230818, live active/401, backup release-qsqifb5s. App SHA 742efb50105ee3a21e13bc6594839c14952c666c5b9fd9771eefbc1de8af1976; semantic 1b018a0363a1d43d05a9f3a28f1eb73f5da28ab59895ea5bfd52c1761075d7d3; panel 03724a8fa64252676f9a29f74338c9ea30132b112363bcb2329e671bbbd1fcf8. 16.87 GB free. 13/13 fixture suites. 
## Live OpenRouter, same fixed 10 scenarios, 22 exact checks
| Route | Correct | Critical errors | Actual USD | Prompt / completion tokens | Time |
|---|---:|---:|---:|---|---:|
| Local deterministic baseline | 19/22 | 1 | 0 | — | — |
| z-ai/glm-5.3-flash | 21/22 | 1 | 0.000144 | 1161 / 261 | 2.259s |
| google/gemini-3.1-flash-lite | 20/22 | 2 | 0.001316 | 1194 / 678 | 2.123s |
| openai/gpt-5-mini | 19/22 | 2 | 0.002592 | 1150 / 1152 | 7.829s |
Total **$0.004052** settled, no unsettled; budget $0.02. GLM best/cheapest on this pilot, not general conclusion. GLM failure ambiguous.rules, Gemini winter.refs + ambiguous.rules, GPT winter.refs + ambiguous.rules + conflict.status. Baseline failure paraphrase.rules, correction.amount/status. All models over-interpreted ambiguous multiplier association; local ambiguity/per-condition guards necessary. 
Live /healthz/story-benchmark after .91: complete, exact same recorded costs, selected_model=z-ai/glm-5.3-flash; shadow states empty, charged 0, unsettled 0. No suitable verified current actual source at first check, no claim that real shadow response succeeded. No user source text or identity sent in benchmark; fixed fixtures only. Future shadow payload whitelist tokens, only current verified official source, max $0.015/day + $0.05 lifetime. Existing production cap unchanged, below target $1/day. 
Next: real source quality, more representative holdout, coherent story-based editorial packet with evidence references only, no hallucinated publication. 

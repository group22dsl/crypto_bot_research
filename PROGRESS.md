# Progress · 2026-12-14

## Implemented and exercised on Ubuntu

1. Ubuntu 22.04.5, x86_64 i7-11370H, Iris Xe, 15 GiB usable RAM, 532 GiB free disk at inspection. Swap in use. Git main had no commits. Base Python 3.12.9 conflicted with standalone pip 3.10. Used project venv only. Native Ollama 0.40.14, pulled qwen3.5:4b.
2. Config validation, SQLite schema, immutable strategy hashes, rollback and restart checks.
3–4. Public Binance history for all three USDC pairs and five intervals, REST book fallback, live WebSocket book updates, independent wallets, stops, fees, benchmark and technical rules.
5. Official X8 pinned to e827ebb422c4b5c402ca5115b887aee86e5ec1ac. Tested entry and custom exit calls on three public histories with constructed existing positions. Fixed LocalTrade order reconstruction. No native lifecycle parity claim.
6. RSS collected 25 CoinDesk, 30 Cointelegraph and 20 Federal Reserve items during probes. One repeat CoinDesk request returned 429. Added backoff. Fed full-text probe returned 685 characters. Native CPU Qwen produced schema-valid cited output. Its reasoning included a questionable RSI interpretation. Review explanations manually.
7. Freqtrade 2026.11 FreqAI LightGBM 4.7.0 trained and predicted on closed data. Two purged chronological validation folds per pair.
8. Streamlit AppTest rendered eleven populated dataframes. Tested HTML, CSV and JSON snapshots.
9. Disposable worker observed 16,200 candles, 15 signal records and five equity rows plus live quotes and concurrent news inference. Stopped, backed up, restored into a separate directory and resumed within the same candle. Both databases passed integrity checks with identical five fills. Stopped both workers. Test data remains isolated under ignored state paths.
10. Native scripts, optional Compose and transfer instructions prepared. No privileged installs. No Git commit or external publication.

## Remaining validation

Docker unavailable on this host. Apple Silicon package installation, native inference speed, cross-machine restore and Compose networking require target hardware. No long soak, forced network failure test, model quality audit or seven-day study performed. Full NFI order adjustment semantics are outside this shared simulator. Monitor service logs, AI coverage and memory during the pilot. Review limitations in RESEARCH.md. The seven-day ledger has not been started.

## Final checks

LAB_PUBLIC_TEST=1 ./lab test passed all six tests in 12.37 seconds. A one-second synthetic deadline initially exposed division by zero in coverage reporting. Fixed the denominator and reran the suite. Ruff passed. Restored dashboard AppTest passed.

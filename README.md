# Crypto Trading Research Lab

Five independent SQLite paper portfolios on a common Binance spot clock. No exchange accounts, API keys, order endpoints, margin or paid inference. The default experiment lasts seven elapsed days from the first successful tick. Read RESEARCH.md before interpreting results.

## Native setup

On Ubuntu use Python 3.12 with venv support, Git and OpenMP runtime. On an M1 use an arm64 terminal, native Python 3.12, Git, libomp and native Ollama. With Homebrew available the Mac prerequisites are `brew install python@3.12 libomp git`. Keep the laptop powered, awake, online and clock synchronized. Leave capacity for model memory and monitor swap. Do not copy virtual environments between CPUs.

Use the directory containing this file. The inspected Ubuntu host already has the project environment and model. For a fresh host run the following after starting the native Ollama app or service.

```sh
./lab install
ollama pull qwen3.5:4b
ollama list
./lab test
LAB_PUBLIC_TEST=1 ./lab test
./lab smoke
```

Install uses a local .venv and a pinned upstream dependency under ignored state/nfi. Direct Python requirements are pinned, transitive versions can vary. Smoke runs one public REST cycle in a printed temporary directory without news workers. Retry after a five-minute boundary if the first download straddles it. Check PROGRESS.md for tested configurations.

## Operate

Set days in settings.json to 7, 30 or 90 before launch. The fee, slip, stop and drawdown fields are fractions. Preserve the same settings, dependencies and source across restarts. In separate terminals in the same project run

```sh
./lab start
./lab dashboard
```

Open [the local dashboard](http://127.0.0.1:8501). Wait for a cycle and check Health for recent quotes, bot state, RSS, errors and inference. Log messages use Unix seconds. Confirm a cited analysis appears. When AI fails, E follows B without a new veto. A shared data or strategy failure skips the batch and logs an error. Start and resume run in the foreground. Stop the worker from another terminal with `./lab stop`. This creates a stop flag. Wait for worker exit before backup. Ctrl+C terminates the foreground process if a network wait delays shutdown. Stop the dashboard separately with Ctrl+C.

```sh
./lab resume
./lab report
```

Reports go under state/live/reports. Day-N snapshots are cumulative at elapsed-day boundaries. UTC daily series are separate CSVs. Final output is generated when the worker observes the deadline. Restart after downtime to finalize. No catch-up trades. For another experiment choose a new directory with `export LAB_STATE=state/next` in every terminal. The native launcher uses exported variables, not an automatically loaded .env file.

## Transfer

Stop the worker. Use a new destination each time. Transfer the source files, exact settings and backup folder securely. Exclude .venv and state. The repository has no automatic Git commit. On the destination install and verify dependencies, compare settings.json with the backup copy and restore before opening the dashboard.

```sh
./lab backup backups/pilot
# On the destination with no state/live directory
./lab restore backups/pilot
./lab resume
```

The backup uses SQLite's snapshot API with an integrity check plus NFI profit cache files. It excludes generated reports and disposable ML artifacts. LightGBM retrains from stored candles. The restore refuses existing directories. For an existing installation use a fresh LAB_STATE. Do not run both copies simultaneously.

## Optional Compose

With Docker Compose v2 and a native Ollama endpoint reachable from the containers at host.docker.internal port 11434, run `docker compose up --build` then `docker compose down` to stop. Use the same state/live bind mount. Never run the native engine alongside Compose. Host loopback may be unreachable from a Linux bridge. Prefer native mode if that happens. Do not expose Ollama publicly. Compose is unverified. Container CPU and memory figures may reflect the VM. For native backups stop Compose first and ensure the files are readable.

## Integration references

- [Binance public REST](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md) and [WebSocket book tickers](https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md)
- [NFI guidance](https://github.com/iterativv/NostalgiaForInfinity) and [FreqAI configuration](https://www.freqtrade.io/en/stable/freqai-configuration/)
- [Qwen 3.5 4B](https://ollama.com/library/qwen3.5:4b) and [Ollama structured responses](https://docs.ollama.com/capabilities/structured-outputs)
- [Federal Reserve usage terms](https://www.federalreserve.gov/disclaimer.htm). Only allowlisted Board press releases are fetched beyond syndication. CoinDesk and Cointelegraph use feed-provided content. Deduplication hashes normalized titles. The newest Fed release is eligible for full text at each poll. The prompt includes a bounded excerpt, previous analysis and recent market context. No tools or model-generated URLs are executed.

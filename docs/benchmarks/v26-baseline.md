# RattleCraft v26 Benchmark Baseline (RC-40)

- **Commit**: `a68d12fa48592e48a728d848cc59bdaea423f25d` (dirty: `True`)
- **Timestamp (UTC)**: `2026-12-25T16:58:09Z`
- **CPU**: AMD EPYC 9D25 126-Core Processor (4 logical cores)
- **RAM**: 7997.8 MiB
- **OS/Kernel**: `Linux-7.0.0-58-generic-x86_64-with-glibc2.39`
- **Python**: `3.12.3`
- **Toolchain**: `cargo rattle 0.1.0-preview.2+af85f4ed9041`
- **Binary**: `/home/hatch/workspace/rattlecraft-issues2/rc40-benchmark/target/release/aura_rattle` (3719344 bytes)
- **Config**: players=`[1, 25, 50, 100]`, edits=`[0, 100000]`, steady_duration=`10.0s`, login_timeout=`90.0s`, login_stagger=`10.0ms`, view_distance=`2`

## Reproduce

```bash
python3 bench/run_benchmark.py --out-json docs/benchmarks/v26-baseline.json --out-md docs/benchmarks/v26-baseline.md
```

## Summary Table

| Players | Edits (loaded) | Login OK | Login p50/p99/max (ms) | Tick p50/p99/max (ms) | >50ms | RSS / Peak HWM (MiB) | Avg Init Chunks | First Chunk (ms) | Login Chunks/s | Steady S2C kbps (total/cli) | Steady C2S kbps | Login Burst S2C kbps |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 (0) | 1/1 | 1663.964 / 1663.964 / 1663.964 | 1.285 / 44.724 / 50.421 | 1/223 | 12.52 / 12.52 | 25.0 | 71.46 | 15.02 | 12.83 / 12.83 | 0.0 | 705.06 |
| 25 | 0 (0) | 25/25 | 23696.238 / 24064.371 / 24083.81 | 40.614 / 185.363 / 216.572 | 70/168 | 66.57 / 71.3 | 25.0 | 348.33 | 25.93 | 273.97 / 10.96 | 0.08 | 1237.89 |
| 50 | 0 (0) | 50/50 | 33697.818 / 34532.081 / 34559.783 | 85.701 / 317.618 / 572.672 | 83/110 | 104.44 / 121.6 | 25.0 | 1742.14 | 35.95 | 423.48 / 8.47 | 0.27 | 1732.01 |
| 100 | 0 (0) | 100/100 | 65505.156 / 66861.139 / 66883.369 | 492.822 / 1620.416 / 1702.331 | 20/20 | 174.6 / 216.72 | 25.0 | 2290.81 | 37.33 | 426.8 / 4.27 | 0.51 | 1862.61 |
| 1 | 100000 (100000) | 1/1 | 4798.249 / 4798.249 / 4798.249 | 1.724 / 47.259 / 54.189 | 1/216 | 18.96 / 18.96 | 25.0 | 392.26 | 5.21 | 13.12 / 13.12 | 0.0 | 264.98 |
| 25 | 100000 (100000) | 25/25 | 30489.955 / 30912.029 / 30921.388 | 90.969 / 798.784 / 1022.567 | 38/58 | 77.61 / 82.71 | 25.0 | 1388.09 | 20.11 | 103.95 / 4.16 | 0.15 | 1024.61 |
| 50 | 100000 (100000) | 50/50 | 49906.707 / 50716.404 / 50723.236 | 87.721 / 315.567 / 8868.324 | 77/104 | 128.27 / 138.73 | 25.0 | 2850.86 | 24.59 | 420.64 / 8.41 | 0.25 | 1262.33 |
| 100 | 100000 (100000) | 100/100 | 73898.218 / 75287.713 / 75324.274 | 248.534 / 7770.313 / 12817.016 | 42/42 | 191.99 / 230.6 | 25.0 | 1377.26 | 33.07 | 580.28 / 5.8 | 0.53 | 1751.6 |

## Methodology Notes

- **Tick timing**: Opt-in telemetry inside `world_tick` enabled via `RATTLECRAFT_BENCH_TICKS=1` and written to `RATTLECRAFT_BENCH_LOG`. Measures full tick body before the 50 ms sleep (`tick_start.elapsed().as_micros()`). Table shows steady-state window ticks (after login burst). Full run including login burst is stored under `tick_ms_all` in JSON.
- **Edits generation**: Deterministic `aura-rattle-state.txt` (`E 0 x y z state`) with 500 edits near spawn (`y=80..84`) and remaining edits spread across `-2000..1980` (`step=20`, `y=60..62`) using benign solid blocks (stone, cobblestone, planks, gold, bricks). Verified end-to-end via `[bench_state] edits_ow=<n>` logged immediately after `load_state`.
- **Login latency**: Measured from TCP connect start to receipt of `0x08` Player Position And Look (after `0x01` Join Game and the initial 5×5 chunk burst at `view-distance=2`). Bots respond to `0x00` Keep Alive and confirm `0x08` with `0x06`.
- **Bandwidth**: Real TCP wire bytes (including VarInt framing and zlib compression). Steady-state columns cover the quiet post-login window; `Login Burst S2C kbps` covers the login + initial chunk burst window.
- **Memory**: `VmRSS` (end of steady state) and `VmHWM` (kernel peak RSS) from `/proc/<pid>/status`.

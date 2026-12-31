# Linux CRM restart memory with signed dependency maps

**The higher restart peak reproduced and was transient.** Private maps raised the process peak in 26 of 32 paired restarts. At the highest sampled RSS, most of the difference was anonymous memory. After 500 ms idle the median difference reversed. Keep the option explicit, particularly for deployments with little memory headroom during concurrent requests.

| Stage and metric, MiB | Default | Private | Paired change |
|---|---:|---:|---:|
| Ready RSS | 55.42 | 54.34 | −0.98 |
| Ready anonymous | 20.40 | 17.72 | −2.58 |
| Highest sampled RSS | 184.87 | 199.29 | +14.35 |
| Anonymous at that sample | 140.78 | 154.36 | +13.36 |
| File-backed at that sample | 44.37 | 45.76 | +1.75 |
| After responses RSS | 184.68 | 199.27 | +14.84 |
| After responses anonymous | 140.26 | 154.11 | +14.17 |
| After responses executable mappings | 42.12 | 43.47 | +1.36 |
| Idle RSS | 174.52 | 173.79 | −1.84 |
| Idle anonymous | 130.20 | 127.94 | −2.24 |
| Idle executable mappings | 42.12 | 43.47 | +1.36 |
| Process peak through shutdown | 184.77 | 199.38 | +14.74 |
| Unsampled control peak | 185.04 | 199.04 | +13.02 |

Columns show medians, with changes computed within pairs before taking the median. Components therefore need not sum to the displayed total. Linux status estimates, smaps and wait4 can differ slightly. The median run had 413 samples. Process peak changes by build pair were +11.36, +7.24, +16.57 and +16.35 MiB. Control peak increased in 12 of 16 pairs. All 832 responses passed across 8 priming launches and 96 restarts.

The [previous +15.43 MiB result](SIGNED_MAPS.md) is consistent with a temporary rise during first traffic. The executable mapping difference remained about the same as anonymous memory fell. The counters cannot distinguish JavaScript objects, garbage collection timing or native allocator behavior. A follow-up could compare Bun heap statistics with RSS at the same checkpoints in separate diagnostic builds. No forced collection or runtime changes were used here. This short run does not assess long-term retention.

## Method

We rebuilt four pairs with the [same pinned inputs and CLI](SIGNED_MAPS.md#method). Each build started with one untimed launch to populate a separate extraction directory. Each restart used a new process, working directory and client asset directory. The runtime marker kept the same inode and modification time. We rotated eight concurrent CRM requests across eight rounds per build pair and alternated launch order within each pair. All launches ran sequentially in a 4 GiB, two-CPU scope on WSL Linux x64. Servers used CPUs 0 and 2, the driver 4 and 6.

The [driver](restart_rss.py) recorded the following measurements in KiB in the [aggregate results](results/restart-rss.json).

- In 32 pairs, it sampled Linux process status during requests with a 2 ms sleep between reads. The highest observed RSS sample includes simultaneous anonymous, file and shared memory counters. A short peak can fall between reads.
- At connection readiness, after all responses and after 500 ms idle, the driver read smaps_rollup and summed RSS across mappings of the executable in smaps. These reads are sequential. Executable mappings can include private modified pages. Anonymous memory includes runtime allocations and stacks as well as the JavaScript heap.
- wait4 reports the process high-water mark through shutdown. The kernel does not break this maximum down by category. Each build pair also ran four additional pairs with the same first four rotations, without sampling or idle time, after the profiled runs. These controls check the direction of the effect under the earlier shutdown policy.

## Reproduce

From compiled-startup follow the [signed benchmark setup](SIGNED_MAPS.md#reproduce) through signed-maps.sh. In the same scope, run the following before removing the private work directory.

```bash
taskset -c 4,6 python3 -B restart_rss.py "$work" >"$work/restarts.json"
python3 -B restart_rss.py "$work/restarts.json"
python3 -B -m unittest
```

The unit suite checks the committed results. No binaries, private keys, source maps or process addresses are included.

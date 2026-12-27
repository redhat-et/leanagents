# Find how many agents fit on one server

Podman has no scheduler, so `density.py` decides whether N agents are too many. The rule is in
the [plan](../../docs/podman-density-plan.md). You need two RHEL servers, one for the agents and
one for the mock model, and a copy of this directory on both. On the second server:

```bash
python3 scripts/mock_llm.py --delay 6.5 --rate 350
```

Some defaults stop you before the hardware does. Change them on the first server:

```bash
loginctl enable-linger
sudo sysctl -w kernel.keys.maxkeys=5000 kernel.keys.maxbytes=500000
sudo sysctl -w net.ipv4.neigh.default.gc_thresh1=4096 \
  net.ipv4.neigh.default.gc_thresh2=8192 net.ipv4.neigh.default.gc_thresh3=16384
```

Run one agent alone first, then more, and compare:

```bash
export LLM_BASE_URL=http://MOCK_SERVER:8080/v1
scripts/run-density.sh tarvik 1
scripts/run-density.sh tarvik 200
uv run scripts/density.py results/density-tarvik-1-* results/density-tarvik-200-*
```

- **Don't end hundreds of agents at the same time.** A server without swap ran out of memory and
  hung. The script stops four containers per second.
- **For memory spikes,** start the mock model with `--spike-rate 1` and run one agent, then with
  `--spike-rate 0.125` for the other runs. Compare with
  `density.py --spikes SPIKE_BASELINE 0.125 BASELINE RUN`.
- **With OpenShell,** use `run-density-openshell.sh`. It needs a gateway with the Podman driver and
  `log_driver = "k8s-file"` under `[containers]` in `~/.config/containers/containers.conf`. With
  journald, log lines are lost.

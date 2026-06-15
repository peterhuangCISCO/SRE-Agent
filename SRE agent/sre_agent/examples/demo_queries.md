# SRE Agent Demo Queries

Use small, time-bounded SPL during demos. These examples are intended for read-only observability investigation through Splunk MCP.

## Service Health By Sourcetype

```spl
search index=* earliest=-60m latest=now
| stats count as events dc(host) as hosts by index sourcetype
| sort - count
| head 20
```

## Recent Errors, Timeouts, And Saturation Signals

```spl
search index=* earliest=-60m latest=now (error OR exception OR timeout OR saturated OR throttled OR unavailable)
| stats count by index sourcetype host
| sort - count
| head 20
```

## Latency Anomaly Candidates

```spl
search index=* earliest=-4h latest=now (latency OR duration OR response_time)
| timechart span=5m avg(latency) as avg_latency p95(latency) as p95_latency count
```

## Ingestion Coverage Gaps

```spl
search index=* earliest=-24h latest=now
| bin _time span=1h
| stats count by _time index sourcetype host
| eventstats avg(count) as baseline by index sourcetype host
| where count < baseline * 0.25
| sort - count
| head 20
```

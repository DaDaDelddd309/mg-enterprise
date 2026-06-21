from prometheus_client import CollectorRegistry, Counter
r = CollectorRegistry()
c = Counter("test_total", "test", ["a", "b"], registry=r)
c.labels("x", "y").inc()
# 看 registry 内容
for collector in list(r._collector_to_names.keys()):
    print("collector:", collector)
    for metric in collector.collect():
        print("metric:", metric.name)
        for sample in metric.samples:
            print("sample:", sample.name, sample.labels, sample.value)
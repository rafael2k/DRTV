"""Recompute random access, slot occupancy, loss and transport bounds."""
import json, math
from pathlib import Path
from statistics import mean
from bench import slots
def rows(name):
    return [json.loads(line) for line in (Path(__file__).resolve().parents[1]/'results'/name).read_text().splitlines()]
def fraction(lengths,p):
    return mean((1-p)**sum(lengths[:i+1]) for i in range(len(lengths)))
for n in (18,30):
    trial=[r for r in rows('interval.jsonl') if r['frames']==n]
    assert [r['start'] for r in trial]==list(range(0,180,n))
    sizes=[v for r in trial for v in r['bytes']]
    assert len(sizes)==180
    counts=[r['slots'] for r in trial]
    assert sum(counts)==sum(map(slots,sizes))
    print(n,'frames', 'rate',sum(sizes)/1500,'PSNR',10*math.log10(255**2/mean(r['mse'] for r in trial)),
          'slots',sum(counts),'range',min(counts),max(counts),'first AU mean bytes',mean(r['bytes'][0] for r in trial),
          'displayed at p=0.01',mean(fraction(list(map(slots,r['bytes'])),.01) for r in trial))
for r in rows('codecs.jsonl'):
    if (r['codec'],r['qp']) in [('vvc',36),('av2',160),('svt',162)]:
        cost=list(map(slots,r['units']))
        assert sum(cost)==r['packets']
        print(r['codec'],'first',.99**cost[0],'average',fraction(cost,.01),
              'burst',mean(1-math.ceil(sum(cost[:i+1])/4)/20 for i in range(16)))
for rate in (42.9,54.98,59.6,122.4):
    print('MSC',rate,'TS+RS ceiling after PAT and PMT', (rate-4*204*8/1000)*184/204)
trial=rows('bench.jsonl')
print('RF sequence mean kbit/s',mean(r['bytes'] for r in trial)*.004,
      'total slots',sum(r['slots'] for r in trial),
      'packet efficiency',sum(r['bytes'] for r in trial)/(124*sum(r['slots'] for r in trial)))

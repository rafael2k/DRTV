#!/usr/bin/env python3
"""Model a conservative receiver which freezes at the first missing AU."""
import json,sys,math
from bench import slots, DU_MAX

for line in sys.stdin:
    row=json.loads(line)
    length=row['units']
    load=list(map(slots,length))
    count=sum(load)
    if count > 72: continue
    # Loss of exactly one of the twenty 100 ms MSC frames, uniformly placed.
    displayed=[]
    for f in range(20):
        s=0
        for n,k in enumerate(load):
            if s+k > f*4:
                displayed.append(n)
                break
            s+=k
        else:
            displayed.append(len(load))
    good=sum(displayed)/(20*len(length))
    # IID packet erasure before application reassembly, no concealment or refresh.
    iid=sum(.99**sum(load[:i+1]) for i in range(len(load)))/len(load)
    print(row['codec'],row['qp'],'total',count,'first',load[0],
          'DU',sum(math.ceil(n/DU_MAX) for n in length),
          'first ok', round(.99**load[0],4),'IID displayed',round(iid,4),
          'one lost frame fraction',round(good,4),displayed if count<=72 else 'exceeds')

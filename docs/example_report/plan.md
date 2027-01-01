# A plan for the van

The day starts with every rack half full, and there is one van with room for 20 bikes, driving from 06:00 to 22:00.
It spends 8 minutes at each stop. The driving times are from the road network, without traffic. A drive takes 30% longer in the rush hours, 07 to 09 and 15 to 18, which is a guess.
People want to make about 4,559 trips on an ordinary working day.
A trip is lost when someone finds the rack empty, or full when they come to park.

| | Trips lost | Share of all trips |
|---|---:|---:|
| Nobody moves any bikes | 504 | 11% |
| The van always drives to where it helps most right now | 371 | 8% |
| The van follows the route from the annealing | 315 | 7% |

The numbers are averages over 200 made-up working days that the search never saw.
The route has 71 stops, is about 187 km long and moves about 200 bikes.

![One working day with the van](plan.gif)

The film is one of those days, where a rack turns orange when it is empty and blue when it is full.

![Where the van drives](plan_map.png)

![How the annealing improves the route](plan_search.png)

The search only looks at 20 made-up days, and on those its route loses 287 trips.
On days it has not seen the same route loses 315, so some of what it found only fits the days it looked at.

## The first stops

| Time | Station | The van |
|---|---|---|
| 06:00 | Sentrum Scene | takes 9 |
| 06:09 | Tøyenbekken | takes 11 |
| 06:20 | Sommerfrydhagen | leaves 7 |
| 06:33 | Fagerheimgata | leaves 11 |
| 06:47 | The Hub | takes 14 |
| 07:05 | AHO | leaves 6 |
| 07:19 | Jens Bjelkes Gate | leaves 7 |
| 07:30 | Bjørvika | takes 16 |
| 07:47 | Bislettgata | leaves 11 |
| 08:01 | Bjølsendumpa | leaves 7 |
| 08:22 | Bankplassen | takes 20 |
| 08:46 | Bjølsen Studentby | leaves 10 |

Every stop is in [plan.csv](plan.csv), where a positive number is bikes the van leaves and a negative number is bikes it takes.
The number of bikes is what the van typically moves at that stop, since it depends on what the day has been like.

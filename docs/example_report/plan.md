# A plan for the van

The day starts with every rack half full, and there is one van with room for 20 bikes, driving from 06:00 to 22:00.
It spends 8 minutes at each stop. The driving times are from the road network, without traffic. A drive takes 30% longer in the rush hours, 07 to 09 and 15 to 18, which is a guess.
On an ordinary working day people made about 4,559 trips, and those days are played through again, trip by trip.
A trip is lost when there is no bike at the rack where it starts, or when the rack where it ends is full and the bike has to be left at another one.

| | Trips lost | Share of all trips |
|---|---:|---:|
| Nobody moves any bikes | 621 | 14% |
| The van always drives to where it helps most right now | 463 | 10% |
| The van follows the route from the annealing | 373 | 8% |

The search looked at 40 of the working days, and the numbers are averages over the other 81.
The route has 65 stops, is about 239 km long and moves about 215 bikes.

![One working day with the van](plan.gif)

The film is one of those days, where a rack turns orange when it is empty and blue when it is full.

![Where the van drives](plan_map.png)

![How the annealing improves the route](plan_search.png)

On the 40 days the search looked at, the route takes away 43% of the lost trips, and on the days it had not seen it takes away 40%.
So a little of what it found only fits the days it looked at.

## The first stops

| Time | Station | The van |
|---|---|---|
| 06:00 | Bankplassen | takes 19 |
| 06:20 | Stavangergata | leaves 10 |
| 06:31 | Bjølsendumpa | leaves 7 |
| 06:48 | Vippetangen vest | takes 16 |
| 07:05 | Fagerheimgata | leaves 12 |
| 07:20 | Tøyenbekken | takes 14 |
| 07:37 | Bentsebrugata | leaves 8 |
| 07:48 | Marcus Thranes gate | leaves 9 |
| 08:03 | Kirkeristen | takes 18 |
| 08:26 | Sofienbergparken nord | leaves 11 |
| 08:39 | Bjørvika | takes 12 |
| 08:55 | Københavngata busstopp | leaves 9 |

Every stop is in [plan.csv](plan.csv), where a positive number is bikes the van leaves and a negative number is bikes it takes.
The number of bikes is what the van typically moves at that stop, since it depends on what the day has been like.

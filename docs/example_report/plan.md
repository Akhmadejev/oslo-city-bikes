# A plan for the van

The day starts with every rack half full, and there is one van with room for 20 bikes, driving from 06:00 to 22:00.
It spends 8 minutes at each stop. The driving times are from the road network, without traffic. A drive takes 30% longer in the rush hours, 07 to 09 and 15 to 18, which is a guess.
On an ordinary working day people made about 4,559 trips, and those days are played through again, trip by trip.
A trip is lost when there is no bike at the rack where it starts, or when the rack where it ends is full and the bike has to be left at another one.

| | Trips lost | Lost trips taken away | Km driven | Trips saved per km | Stops | Bikes moved |
|---|---:|---:|---:|---:|---:|---:|
| Nobody moves any bikes | 621 | | | | | |
| The same round every day | 440 | 29% | 205 | 0.9 | 71 | 132 |
| Always to where it helps most right now | 463 | 25% | 166 | 1.0 | 79 | 208 |
| Simulated annealing | 380 (370 to 387) | 39% | 142 | 1.7 | 59 | 194 |
| Simulated quantum annealing | 387 (383 to 391) | 38% | 137 | 1.7 | 51 | 191 |

Each of the two searches was run 5 times with different random numbers. Their rows have the average of the runs, with the best and the worst run in brackets.
The two searches looked at a third of the working days, 40 of them, and got the same number of tries. The numbers are averages over the other 81, which no search has seen.
When routes are compared, a kilometre of driving counts as 0.2 of a lost trip, so that the van does not cross town for a single bike.
The plan below follows the route from "Simulated annealing", which did best on the days the searches looked at.

![One working day with the van](plan.gif)

The film is one of those days, where a rack turns orange when it is empty and blue when it is full.

![Where the van drives](plan_map.png)

![How the two searches improve the route](plan_search.png)

On the 40 days the searches looked at, the route takes away 43% of the lost trips, and on the days they had not seen it takes away 40%.
So a little of what the search found only fits the days it looked at.

## The first stops

| Time | Station | The van |
|---|---|---|
| 06:00 | Vippetangen vest | takes 15 |
| 06:14 | AHO | leaves 5 |
| 06:25 | Fagerheimgata | leaves 10 |
| 06:38 | The Hub | takes 13 |
| 06:48 | Kirkeristen | takes 7 |
| 07:07 | Sofienbergparken nord | leaves 9 |
| 07:16 | Sofienbergparken nordvest | leaves 8 |
| 07:29 | Bjørvika | takes 16 |
| 07:43 | Landstads gate | leaves 8 |
| 07:53 | Uelands gate | leaves 9 |
| 08:07 | Tøyenbekken | takes 19 |
| 08:23 | Stavangergata | leaves 13 |

Every stop is in [plan.csv](plan.csv), where a positive number is bikes the van leaves and a negative number is bikes it takes.
The number of bikes is what the van typically moves at that stop, since it depends on what the day has been like.

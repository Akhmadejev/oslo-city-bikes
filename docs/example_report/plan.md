# A plan for the van

The day starts with every rack half full, and there is one van with room for 20 bikes, driving from 06:00 to 22:00.
It spends 8 minutes at each stop. The driving times are from the road network, without traffic. A drive takes 30% longer in the rush hours, 07 to 09 and 15 to 18, which is a guess.
On an ordinary working day people made about 4,559 trips, and those days are played through again, trip by trip.
A trip is lost when there is no bike at the rack where it starts, or when the rack where it ends is full and the bike has to be left at another one.

| | Trips lost | Lost trips taken away | Km driven | Stops | Bikes moved |
|---|---:|---:|---:|---:|---:|
| Nobody moves any bikes | 621 | | | | |
| The same round every day | 440 | 29% | 205 | 71 | 132 |
| Always to where it helps most right now | 463 | 25% | 166 | 79 | 208 |
| Simulated annealing | 383 | 38% | 143 | 64 | 199 |
| Simulated quantum annealing | 391 | 37% | 135 | 52 | 178 |

The two searches looked at 40 of the working days and got the same number of tries, and the numbers are averages over the other 81.
When routes are compared, a kilometre of driving counts as 0.2 of a lost trip, so that the van does not cross town for a single bike.
The plan below follows the route from "Simulated annealing", which did best on the days the searches looked at.

![One working day with the van](plan.gif)

The film is one of those days, where a rack turns orange when it is empty and blue when it is full.

![Where the van drives](plan_map.png)

![How the two searches improve the route](plan_search.png)

On the 40 days the searches looked at, the route takes away 42% of the lost trips, and on the days they had not seen it takes away 38%.
So a little of what the search found only fits the days it looked at.

## The first stops

| Time | Station | The van |
|---|---|---|
| 06:00 | Bankplassen | takes 19 |
| 06:20 | Stavangergata | leaves 10 |
| 06:29 | Bentsebrugata | leaves 6 |
| 06:47 | Vippetangen vest | takes 16 |
| 07:02 | Alexander Kiellands Plass | leaves 6 |
| 07:14 | Sentrum Scene | takes 8 |
| 07:28 | Sofienbergparken nord | leaves 10 |
| 07:37 | Sofienbergparken nordvest | leaves 8 |
| 07:50 | Tøyenbekken | takes 19 |
| 08:03 | Landstads gate | leaves 9 |
| 08:13 | Uelands gate | leaves 8 |
| 08:27 | Bjørvika | takes 19 |

Every stop is in [plan.csv](plan.csv), where a positive number is bikes the van leaves and a negative number is bikes it takes.
The number of bikes is what the van typically moves at that stop, since it depends on what the day has been like.

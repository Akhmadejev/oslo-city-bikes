# Where do Oslo's city bikes go?

I like to cycle, and the annoying thing with city bikes is always the same, you walk to the station and the rack is empty.
After a few mornings like that I started wondering where the bikes actually go.

Oslo City Bike publishes every single trip as open data, so I figured I could just find out.
This is a side project I made for fun.

## Where the bikes go

The 2026 season ran from April to November and had about 1.1 million trips between 276 stations.

![Map of stations that lose and gain bikes in the morning rush](docs/example_report/morning_map.png)

Each dot is a station, where the orange ones lose bikes between 07:00 and 09:00 on working days and the blue ones gain them.
So the bikes leave the areas where people live, north and east of the centre, and end up in the centre and down by the harbour.

| Loses most bikes | Per morning | Room for | Gains most bikes | Per morning | Room for |
|---|---:|---:|---|---:|---:|
| Fagerheimgata | 12.2 | 33 | Bankplassen | 28.4 | 39 |
| Sofienbergparken nordvest | 10.4 | 30 | Vippetangen vest | 22.3 | 30 |
| Jens Bjelkes Gate | 10.1 | 20 | Tøyenbekken | 21.1 | 30 |
| Uelands gate | 9.4 | 36 | Bjørvika | 18.1 | 30 |
| Henrik Wergelands allé | 9.3 | 35 | Kirkeristen | 15.6 | 24 |

## Empty racks or full racks?

I started out annoyed about empty racks, but the full racks turned out to be the bigger problem.

![The number of bikes at two stations through a day](docs/example_report/station_day.png)

This is an average working day at the station that loses the most bikes and at the one that gains the most, if nobody drove any bikes around.
Fagerheimgata is down about 20 bikes by early afternoon and has room for 33, so a rack that starts the day full gets through it fine.
Bankplassen has room for 39 and is up about 40 by lunch, so even if it started the day empty it would be full before noon.

## Not every day is the same

![Trips per day through the season](docs/example_report/season.png)

Rain matters a lot, since a working day with rain had 28 percent fewer trips than a dry one in the same month.
In the school holidays people cycle more through the day but less to work, so the morning rush gets smaller.

The full report is in [docs/example_report/report.md](docs/example_report/report.md), and what I would do with it if the bikes were mine is in [docs/if_i_ran_the_bikes.md](docs/if_i_ran_the_bikes.md).
The notebook [notebooks/walkthrough.ipynb](notebooks/walkthrough.ipynb) goes through the whole thing step by step.

## How would I move them back?

Knowing where the bikes go made me wonder what I would do about it if I was the one driving the van.
So I built a small planner where you say how many bikes each rack starts the day with, and it looks for a route for the van.

![One working day with the van driving its route](docs/example_report/plan.gif)

The working days of the season are played through again, trip by trip, and a trip is lost when there is no bike where it starts or no free place where it ends.
In the film a rack turns orange when it is empty and blue when it is full, and the van drives on the real streets with driving times from OpenStreetMap.

I tried four ways of planning the route, from the simple to the thorough.

| One van, every rack half full in the morning | Trips lost | Km driven | Trips saved per km |
|---|---:|---:|---:|
| Nobody moves any bikes | 621 | | |
| The same round every day | 440 | 205 | 0.9 |
| Always to where it helps most right now | 463 | 166 | 1.0 |
| Simulated annealing | 380 (370 to 387) | 142 | 1.7 |
| Simulated quantum annealing | 387 (383 to 391) | 137 | 1.7 |

- The same round every day goes between the ten racks that gain most bikes and the ten that lose most, which is what I would have planned from the first map alone.
- Always to where it helps most right now looks at the racks as they are and drives to the best next stop.
- Simulated annealing starts from that route and keeps trying small changes to it.
- Simulated quantum annealing does the same with several copies of the route that are slowly pulled together, which is how a quantum annealer is imitated on an ordinary computer.

That is out of about 4,560 trips a day.
The searches only get to look at a third of the working days, and the numbers are from the other two thirds, so a route is not judged on the days it was fitted to.
Both searches are random, so I ran each of them five times to see how far apart the runs land, and the brackets have the best and the worst run.

![How the two searches improve the route](docs/example_report/plan_search.png)

The quantum search finds a good route faster, but the ordinary one passes it about halfway and ends a little lower.
Both lose far fewer trips than the simple ways, and drive less to do it.

![The route the van drives, coloured by the time of day](docs/example_report/plan_map.png)

This is the route from simulated annealing, where the van spends the day taking bikes from the centre and leaving them at the racks to the north.

What surprised me most is how much the morning matters.
If every rack starts the day with what it needs, only 281 trips are lost with no van at all.
A second van on the bad start only gets it down to about 290.

```
python -m bysykkel plan --runs 5
python -m bysykkel plan --start ready --vans 2
python -m bysykkel plan --start my_morning.csv
```

The first one is what the table is from, and without `--runs` each search is run once.
The last one reads the bikes at each rack from a file with the columns `station` and `bikes`.
How big the van is, how long a stop takes, when it works and how much slower the rush hours are, those are my own guesses and can all be changed, see `python -m bysykkel plan --help`.
The film lasts half a minute, and `--film-seconds 60` makes a slower one.
The plan ends up in `reports/plan.md`, and there is an example in [docs/example_report/plan.md](docs/example_report/plan.md).

## So where do I find a bike?

The rack I use is Spikersuppa Vest, next to Nationaltheatret, so that is the one I looked up.

```
python -m bysykkel station "Spikersuppa Vest"
```

```
Spikersuppa Vest, room for 42 bikes
Bikes on an average working day, compared with 05:00: +2 at 08:00, +8 at 09:00, +14 at 12:00, +16 at 17:00.
Most bikes arrive between 08:00 and 09:00.
For a free place, the closest racks that lose bikes in the morning:
  Aker Brygge 2 mot Rådhusplassen, 420 m, -1.9 bikes in the rush
  Huitfeldts gate, 730 m, -1.8 bikes in the rush
  Vår Frelsers gravlund, 770 m, -1.7 bikes in the rush
```

It turns out my rack is one of those that fill up through the day, and not one that drains, which explains the empty mornings.

- Before eight the bikes have not come in yet, so that is when I find it empty, and by nine it is up eight bikes and still rising.
- From lunch on it holds about fifteen bikes more than in the morning and has room for 42, so in the afternoon there is both a bike and a free place.
- If I cycle on to Bankplassen, Vippetangen vest or Tøyenbekken after ten, I should not count on a free place there and aim for a rack a few streets away.

The same command works for any rack, and for one that drains it shows where the closest bikes are.

## Run it

You need Python 3.10 or newer.

```
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS and Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m bysykkel run --from 2026-04 --to 2026-11
```

The first run downloads about 200 MB of trips, and the report ends up in `reports/report.md`.
You run the tests with `pytest`, and they do not need network.

## How it works

| Step | What happens |
|---|---|
| Fetch | Downloads the trips, one file per month. |
| Load | Stores each file exactly as it was published. |
| Check | Counts the rows that break six rules, and stops the run if too many are bad. |
| Model | Builds the clean tables, with the trips in Oslo time. |
| Extras | Fetches the weather, the station sizes, the driving times and a map of Oslo, and works out the kind of day for every date. |
| Report | Writes the key figures, the stations that drain and fill, and four figures. |
| Plan | Plays the working days through again and looks for a route for the van. |

The code is in `src/bysykkel/`, with the SQL kept in its own files in `src/bysykkel/sql/`, and the tests are in `tests/`.

## Limits

- Trips only show the demand that was met, so a station that was already empty has no departures and one that was already full has no arrivals, and the real problem is bigger than the numbers show.
- The trip files do not say how many bikes were at a station or when the operator moved bikes around.
- This is one season, and the school holidays are typed in for 2026 only.
- The planner plays back the same trips, so it has the same blind spot, the driving times are without traffic, and what the van can do is guessed and not from the operator.

## Data and licence

The trips and the station list are from [Oslo City Bike](https://oslobysykkel.no/en/apne-data/historisk) (NLOD 2.0), the map is from Kartverket (CC BY 4.0), the weather is from [Open-Meteo](https://open-meteo.com) (CC BY 4.0), and the driving times and the roads are from [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL) through the route planner [OSRM](https://project-osrm.org).

The code is under the MIT licence.

# Oslo City Bike, the season in numbers

Period: 2026-04-01 to 2026-11-30

## Key figures

- Trips: 1,088,090
- Days with trips: 243, of which 168 working days
- Stations in use: 276
- Median trip length: 9.0 minutes
- Busiest day: Monday 6 July, with 8,789 trips

## The season

![Trips per day through the season](season.png)

A wet working day had 28 percent fewer trips than a dry working day in the same month. That is 26 wet days against 95 dry ones, where a wet day has at least 1 mm of rain between 06:00 and 22:00, and school holidays are left out.

## The kinds of day

![Trips per hour of the day for each kind of day](hourly.png)

| Kind of day | Days | Trips per day | Trips in the morning rush |
|---|---:|---:|---:|
| Ordinary working days | 121 | 4,631 | 923 |
| Working days in school holidays | 46 | 6,196 | 792 |
| Squeezed days, between a public holiday and a weekend | 1 | 2,844 | 584 |

## The morning rush

Bikes leaving minus bikes arriving between 07:00 and 08:59, per working day.
Public holidays are counted with the weekends. In this period: 2 April (Maundy Thursday), 3 April (Good Friday), 6 April (Easter Monday), 1 May (Labour Day), 14 May (Ascension Day), 25 May (Whit Monday).

![Map of stations that lose and gain bikes in the morning](morning_map.png)

These stations lose bikes and need some delivered before the rush.

| Station | Room for | Leaving | Arriving | Net outflow |
|---|---:|---:|---:|---:|
| Fagerheimgata | 33 | 14.1 | 1.9 | 12.2 |
| Sofienbergparken nordvest | 30 | 12.0 | 1.6 | 10.4 |
| Jens Bjelkes Gate | 20 | 11.5 | 1.4 | 10.1 |
| Uelands gate | 36 | 9.9 | 0.5 | 9.4 |
| Henrik Wergelands allé | 35 | 10.3 | 0.9 | 9.3 |
| Sofienbergparken nord | 33 | 10.8 | 1.5 | 9.3 |
| Bislettgata |  | 11.0 | 1.8 | 9.2 |
| Marcus Thranes gate | 30 | 12.2 | 3.0 | 9.2 |
| Sommerfrydhagen | 21 | 10.5 | 1.5 | 9.1 |
| Olaf Ryes plass | 35 | 11.4 | 2.4 | 9.0 |

These stations gain bikes, and the problem there is finding a free place to park.

| Station | Room for | Leaving | Arriving | Net outflow |
|---|---:|---:|---:|---:|
| Bankplassen | 39 | 0.4 | 28.7 | -28.4 |
| Vippetangen vest | 30 | 0.6 | 22.9 | -22.3 |
| Tøyenbekken | 30 | 2.2 | 23.3 | -21.1 |
| Bjørvika | 30 | 4.6 | 22.7 | -18.1 |
| Kirkeristen | 24 | 1.8 | 17.4 | -15.6 |
| The Hub | 21 | 2.8 | 17.7 | -14.8 |
| Tjuvholmen | 30 | 3.7 | 16.7 | -12.9 |
| Sentrum Scene | 24 | 1.0 | 12.8 | -11.8 |
| Torggata | 30 | 4.6 | 16.2 | -11.6 |
| Vaterlandsparken | 41 | 2.3 | 12.7 | -10.4 |

On one morning in ten, these stations get more bikes than they have room for: Bankplassen, Vippetangen vest, Tøyenbekken, The Hub.

## A day at two stations

The station that loses most bikes in the morning, and the one that gains most.

![The number of bikes at two stations through a day](station_day.png)

## Data quality

| Check | Status | Bad rows | Share |
|---|---|---:|---:|
| A time, duration or station id is missing | ok | 0 | 0.000% |
| A time or duration cannot be read as a timestamp or a whole number | ok | 0 | 0.000% |
| The trip is shorter than one minute or ends before it starts | warn | 623 | 0.057% |
| The stated duration differs from end minus start by more than two seconds | ok | 0 | 0.000% |
| A station position lies outside Oslo | ok | 0 | 0.000% |
| The same trip appears more than once | ok | 0 | 0.000% |

## Sources

- Trips and station sizes: Oslo City Bike open data, Norwegian Licence for Open Government Data (NLOD) 2.0.
- Weather: Open-Meteo historical weather, CC BY 4.0.
- Map: © Kartverket, CC BY 4.0.
- School holidays: the City of Oslo's school calendar.

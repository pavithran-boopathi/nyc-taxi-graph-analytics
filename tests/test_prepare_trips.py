import pandas as pd

from taxi_graph.loader import BRONX_ZONES, prepare_trips


def make_trips(rows):
    return pd.DataFrame(
        rows,
        columns=[
            "tpep_pickup_datetime", "tpep_dropoff_datetime",
            "PULocationID", "DOLocationID", "trip_distance", "fare_amount",
        ],
    )


def test_keeps_valid_trip_and_formats_timestamps():
    trips = make_trips([("2022-03-01 08:15:30", "2022-03-01 08:40:00", 3, 18, 2.4, 11.5)])
    result = prepare_trips(trips)
    assert len(result) == 1
    assert result.iloc[0]["tpep_pickup_datetime"] == "2022-03-01T08:15:30"
    assert result.iloc[0]["tpep_dropoff_datetime"] == "2022-03-01T08:40:00"


def test_drops_trips_outside_the_zone_set():
    outside = next(z for z in range(1, 266) if z not in BRONX_ZONES)
    trips = make_trips([
        ("2022-03-01 08:00:00", "2022-03-01 08:20:00", 3, outside, 3.0, 12.0),
        ("2022-03-01 08:00:00", "2022-03-01 08:20:00", outside, 3, 3.0, 12.0),
    ])
    assert prepare_trips(trips).empty


def test_drops_noise_at_the_thresholds():
    trips = make_trips([
        ("2022-03-01 08:00:00", "2022-03-01 08:20:00", 3, 18, 0.1, 12.0),  # distance not > 0.1
        ("2022-03-01 08:00:00", "2022-03-01 08:20:00", 3, 18, 3.0, 2.5),   # fare not > 2.5
        ("2022-03-01 08:00:00", "2022-03-01 08:20:00", 3, 18, 0.11, 2.51),  # just inside
    ])
    result = prepare_trips(trips)
    assert len(result) == 1
    assert result.iloc[0]["trip_distance"] == 0.11


def test_zone_list_has_no_duplicates():
    assert len(BRONX_ZONES) == len(set(BRONX_ZONES)) == 43

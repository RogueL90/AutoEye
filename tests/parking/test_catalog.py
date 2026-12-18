from autoeye.parking.catalog import Catalog, parse_catalog


def test_metadata_only():
    data = {
        "data": [
            {
                "cctv": {
                    "index": "99",
                    "inService": "false",
                    "location": {
                        "district": "4",
                        "locationName": "North ramp",
                        "latitude": "37.7",
                        "longitude": "-122.39",
                    },
                    "recordTimestamp": {
                        "recordDate": "2026-12-01",
                        "recordTime": "14:01:00",
                    },
                    "imageData": {
                        "streamingVideoURL": "Not Reported",
                        "static": {
                            "currentImageURL": "https://example.org/still",
                            "currentImageUpdateFrequency": "5",
                        },
                    },
                }
            },
            {
                "cctv": {
                    "location": {
                        "district": "4",
                        "locationName": "invalid",
                        "latitude": "nan",
                        "longitude": "180",
                    }
                }
            },
        ]
    }
    (parsed,) = parse_catalog(data)
    assert parsed["snapshot_interval_s"] == 300 and parsed["in_service"] is False
    assert (
        not parsed["stream_url"] and parsed["record_at"] == "2026-12-01T22:01:00.000Z"
    )
    data["data"][0]["cctv"]["index"] = "33"
    calls = []
    catalog = Catalog(lambda endpoint: calls.append(endpoint) or data)
    (result,) = catalog.cameras("a")
    assert result["id"] == parsed["id"] and result["observed_at"] is None
    assert (
        not result["can_preview"]
        and not result["can_record"]
        and not result["can_search"]
    )
    assert "snapshot_url" not in result and "stream_url" not in result
    assert catalog.cameras("a") == [result] and calls == ["a"]
    catalog.tried = None
    data["data"] = []
    assert catalog.cameras("a") == [result] and calls == ["a", "a"]

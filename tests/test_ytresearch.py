from datetime import datetime, timezone

from engine import ytresearch


def test_search_lists_the_most_viewed_with_length_and_survives_an_error():
    def call(method, url, token):
        if "/search?" in url:
            return 200, {}, {"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}]}
        return 200, {}, {"items": [
            {"id": "a", "snippet": {"title": "t1", "channelTitle": "c1", "publishedAt": "2026-11-01T00:00:00Z"}, "statistics": {"viewCount": "10"}, "contentDetails": {"duration": "PT59S"}},
            {"id": "b", "snippet": {"title": "t2", "channelTitle": "c2", "publishedAt": "2026-11-02T00:00:00Z"}, "statistics": {"viewCount": "500"}, "contentDetails": {"duration": "PT10M5S"}}]}
    got = ytresearch.search("t", "q", datetime(2026, 11, 1, tzinfo=timezone.utc), call)
    assert [r["id"] for r in got] == ["b", "a"] and got[0]["seconds"] == 605 and got[1]["seconds"] == 59
    assert ytresearch.search("t", "q", datetime(2026, 11, 1, tzinfo=timezone.utc), lambda *a, **k: (403, {}, {"error": "x"}))[0]["error"] == 403


def test_measure_topic_reports_the_top_video_the_lakh_count_and_the_best_small_channel(tmp_path):
    def call(method, url, token):
        if "/search?" in url:
            return 200, {}, {"items": [{"id": {"videoId": x}} for x in "abc"]}
        if "/channels?" in url:
            return 200, {}, {"items": [{"id": "big", "statistics": {"subscriberCount": "9000000"}}, {"id": "tiny", "statistics": {"subscriberCount": "4000"}},
                                       {"id": "hidden", "statistics": {}}]}
        def v(i, ch, views, dur):
            return {"id": i, "snippet": {"title": i, "channelTitle": ch, "channelId": ch}, "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": dur}}
        return 200, {}, {"items": [v("a", "big", 2_000_000, "PT50S"), v("b", "tiny", 150_000, "PT12M"), v("c", "hidden", 900, "PT5M")]}
    r = ytresearch.measure_topic("t", "Topic", "q", datetime(2026, 11, 1, tzinfo=timezone.utc), call)
    assert r["top"]["id"] == "a" and r["over_1_lakh"] == 2 and r["top_long"]["id"] == "b" and r["top_small"]["id"] == "b" and r["videos"] == 3
    p = tmp_path / "c.json"
    p.write_text('{"x": [{"topic": "A", "q": "a"}, {"topic": "B", "q": "b"}, {"topic": "C", "q": "c"}]}')
    got = ytresearch.measure("x", p, 30, 2, call, token_fn=lambda ch: "t")
    assert [g["topic"] for g in got] == ["A", "B"] and "Topic" not in ytresearch.measure_table("x", got, 30).splitlines()[0]
    stop = ytresearch.measure("x", p, 30, 3, lambda *a, **k: (403, {}, {"error": "quota"}), token_fn=lambda ch: "t")
    assert len(stop) == 1 and stop[0]["error"] == 403 and "search failed 403" in ytresearch.measure_table("x", stop, 30)

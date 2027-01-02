

def test_the_audit_is_told_his_intro_replaces_line_1(monkeypatch):
    import json as _j
    from engine import audit
    from types import SimpleNamespace
    sent = {}
    def req(url, method=None, data=None, headers=None, timeout=None):
        sent["body"] = _j.loads(data)
        return {}, _j.dumps({"candidates": [{"content": {"parts": [{"text": '{"score": 8}'}]}}]})
    monkeypatch.setattr(audit.xray, "upload", lambda video, key, req=None: {"uri": "u"})
    p = SimpleNamespace(script={"scenes": [{"vo": "a"}]}, ids={"intro": {"clip": "x"}}, topic={"intro": {"text": "Sab kehte hain"}})
    audit.watch("v.mp4", p, key="k", req=req)
    assert "REPLACES line 1" in sent["body"]["contents"][0]["parts"][1]["text"]

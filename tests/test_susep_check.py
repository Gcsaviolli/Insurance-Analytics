import io
import zipfile

from etl import susep_check


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("SES_Balanco.csv", "a;b\r\n" * 5000)
        zf.writestr("Ses_diversos.csv", "descricao;valor\r\nData_Final      ;202610\r\n")
    return buf.getvalue()


def test_parse_data_final():
    assert susep_check.parse_data_final(b"descricao;valor\r\nData_Final   ;202609\r\n") == "202609"
    assert susep_check.parse_data_final(b"descricao;valor\r\n") is None


def test_local_data_final(tmp_path):
    p = tmp_path / "BaseCompleta.zip"
    p.write_bytes(_zip_bytes())
    assert susep_check.local_data_final(p) == "202610"
    assert susep_check.local_data_final(tmp_path / "nao_existe.zip") is None


def test_remote_reads_only_ranges(monkeypatch):
    blob = _zip_bytes()
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "HEAD":
            return httpx.Response(200, headers={"content-length": str(len(blob))})
        start, end = request.headers["range"].removeprefix("bytes=").split("-")
        return httpx.Response(206, content=blob[int(start) : int(end) + 1])

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        susep_check.httpx, "Client", lambda **kw: real_client(transport=transport, **kw)
    )
    out = susep_check.remote_data_final("https://exemplo.invalid/BaseCompleta.zip")
    assert out["data_final"] == "202610"

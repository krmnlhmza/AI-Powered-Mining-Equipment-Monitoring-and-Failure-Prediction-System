"""AssetOpsBench mining package: leak-freedom, scenario consistency, tool behaviour."""

import csv
import json
import os
import re

import pytest

from aob import build_scenarios
from aob.common import SCENARIO_DIR, SERVED_DIR
from aob.mining_server import tools as T

# Simülatörün iç durumunu taşıyan alan adları (truth.json'daki ve ikizdeki adlar)
TRUTH_KEYS = re.compile(r"true_|damage|wear|onset|seed|cut_index|^gas$|unit$", re.I)


def _mcp_gerekli():
    """CI'daki 'mcp-server' işi REQUIRE_MCP=1 verir: orada atlamak yerine başarısız olsun."""
    if os.environ.get("REQUIRE_MCP") == "1":
        import mcp  # noqa: F401
    else:
        pytest.importorskip("mcp")


@pytest.fixture(autouse=True)
def _temiz_is_emirleri():
    T._created_work_orders.clear()
    yield
    T._created_work_orders.clear()


def _served_files():
    for root, _, files in os.walk(SERVED_DIR):
        for f in files:
            yield os.path.join(root, f)


# ── Sızıntı: ajanın görebildiği hiçbir şey simülatörün gerçeğini taşımaz ──
def _keys(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _keys(v)
    elif isinstance(x, list):
        for v in x:
            yield from _keys(v)


def test_sunulan_veride_gercek_alan_yok():
    for path in _served_files():
        with open(path, encoding="utf-8") as f:
            keys = (next(csv.reader(f)) if path.endswith(".csv") else set(_keys(json.load(f))))
        # "unit" (ölçü birimi) serbest; simülatör alanları yasak
        bad = [k for k in keys if TRUTH_KEYS.search(k) and k != "unit"]
        assert not bad, f"{path}: {bad}"


def test_araclar_gercek_klasorunu_hic_acmaz(monkeypatch):
    """Tüm araçları çağırırken açılan her dosya served/ altında olmalı."""
    import builtins
    acilan, gercek_open = [], builtins.open

    def izle(file, *a, **k):
        acilan.append(os.path.abspath(str(file)))
        return gercek_open(file, *a, **k)

    for fn in (T._json, T._csv):
        fn.cache_clear()
    monkeypatch.setattr(builtins, "open", izle)
    for aid in [a["asset_id"] for a in T.list_assets()["assets"]] + ["YOK_1"]:
        T.get_asset_details(aid)
        T.get_sensor_data(aid, last_hours=48)
        T.get_anomaly_status(aid)
        T.get_anomaly_events(aid)
        T.get_rul_prediction(aid)
        T.get_rul_history(aid)
        T.list_work_orders(aid)
    T.search_maintenance_knowledge("bearing vibration")
    T.get_current_time()
    monkeypatch.undo()
    assert acilan and all(p.startswith(os.path.abspath(SERVED_DIR)) for p in acilan)
    src = open(os.path.join(os.path.dirname(T.__file__), "tools.py"), encoding="utf-8").read()
    assert "TRUTH_DIR" not in src and "data.simulator" not in src


def test_metan_sunulmuyor():
    header = open(os.path.join(SERVED_DIR, "telemetry", "LH517i_001.csv")).readline()
    assert "gas" not in header
    assert "error" in T.get_sensor_data("LH517i_001", ["gas"])


# ── Senaryolar ─────────────────────────────────────────────
def _scenario_dirs():
    return sorted(d for d in os.listdir(SCENARIO_DIR) if d.startswith("scenario_"))


def test_yirmi_senaryo_ve_dosyalari():
    dirs = _scenario_dirs()
    assert len(dirs) == 20
    for d in dirs:
        p = os.path.join(SCENARIO_DIR, d)
        for f in ("question.txt", "groundtruth.txt", "manifest.json", "scenario_meta.json"):
            assert os.path.exists(os.path.join(p, f)), f"{d}/{f}"
        gold = json.loads(open(os.path.join(p, "groundtruth.txt")).read())
        q = open(os.path.join(p, "question.txt")).read()
        anahtarlar = q.split("exactly these keys: ")[1].split(". No other")[0].split(", ")
        assert anahtarlar == list(gold), d
        assert json.load(open(os.path.join(p, "scenario_meta.json")))["scoring_method"] == "static_json"


def test_senaryo_cevaplari_sunulan_veriyle_tutarli():
    """Kayıtlı doğru cevaplar, araçların bugünkü çıktısından yeniden hesaplananla aynı."""
    for s in build_scenarios.build():
        gold = json.loads(open(os.path.join(SCENARIO_DIR, f"scenario_{s['id']}",
                                            "groundtruth.txt")).read())
        assert gold == s["answer"], s["id"]


def test_her_tur_temsil_ediliyor():
    turler = {json.load(open(os.path.join(SCENARIO_DIR, d, "scenario_meta.json")))["subtype"]
              for d in _scenario_dirs()}
    assert turler == {"data_retrieval", "anomaly", "rul", "decision", "boundary"}


# ── Araç davranışı ──────────────────────────────────────────
def test_bilinmeyen_makine_acik_hata_doner():
    for fn in (T.get_asset_details, T.get_anomaly_status, T.get_rul_prediction, T.get_rul_history):
        out = fn("LH517i_009")
        assert "error" in out and "LH517i_001" in out["known_assets"]


def test_yetersiz_veride_rul_yok():
    out = T.get_rul_prediction("LH517i_004")
    assert "error" in out and "rul_hours" not in out


def test_veri_disi_zaman_penceresi():
    out = T.get_sensor_data("TH551i_001", start="2026-10-01T00:00:00Z", end="2026-10-02T00:00:00Z")
    assert out["readings_in_window"] == 0 and "Data available from" in out["message"]
    assert "error" in T.get_sensor_data("TH551i_001", start="dün")


def test_ornekleme_sinirli_istatistik_tam():
    out = T.get_sensor_data("LH517i_001", ["vibration"], last_hours=200, max_points=20)
    assert len(out["readings"]) <= 21 and out["readings_in_window"] > 300
    assert out["readings"][-1]["timestamp"] == T.get_current_time()["current_time"]


def test_is_emri_olusturma():
    assert "error" in T.create_work_order("TH551i_002", "x", priority="asap")
    wo = T.create_work_order("TH551i_002", "Inspect drive motor winding", "urgent", "motor_winding")
    assert wo["created"]["status"] == "open"
    acik = T.list_work_orders("TH551i_002", status="open")["work_orders"]
    assert any(w["work_order_id"] == wo["created"]["work_order_id"] for w in acik)


def test_bilgi_tabani_aramasi():
    top = T.search_maintenance_knowledge("methane gas level")["results"][0]
    assert top["doc_id"] == "KB-SCOPE"
    top = T.search_maintenance_knowledge("drive motor current too high")["results"][0]
    assert top["component"] == "motor_winding"


# ── Donmuş veri = gerçek modellerin çıktısı ────────────────────
def test_donmus_rul_modelden_yeniden_uretilir():
    from aob import build_frozen as B
    case = next(c for c in B.CASES if c["asset_id"] == "TH551i_002")
    b = B.build_case(case, B._models(), [])
    son = next(r for r in reversed(b["rul"]) if r is not None)
    beklenen = B.rul_record(son, b["snaps"][-1], b["meta"])
    sunulan = T.get_rul_prediction("TH551i_002")
    # torch/BLAS sürümleri arasında küçük kayan nokta farkları olabilir (CI ↔ yerel)
    assert abs(sunulan["rul_hours"] - beklenen["rul_hours"]) <= 0.5
    assert sunulan["likely_failing_component"] == beklenen["likely_failing_component"]


def test_mcp_sunucusu_araclari_kaydeder():
    _mcp_gerekli()
    import asyncio
    import importlib.util
    path = os.path.join(os.path.dirname(T.__file__), "main.py")
    spec = importlib.util.spec_from_file_location("mining_main", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    adlar = {t.name for t in asyncio.run(mod.mcp.list_tools())}
    assert adlar == {f.__name__ for f in T.TOOLS}


def test_mcp_sunucusu_stdio_uzerinden_calisir():
    """Sunucuyu ayrı süreçte başlatıp gerçek MCP istemcisiyle konuşur (AOB ajanları gibi).
    `mcp` uygulama bağımlılığı değil (pydantic sürümü çakışır); yalnız kuruluysa koşar."""
    _mcp_gerekli()
    import asyncio
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def konus():
        p = StdioServerParameters(command=sys.executable,
                                  args=[os.path.join(os.path.dirname(T.__file__), "main.py")])
        async with stdio_client(p) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                adlar = {t.name for t in (await s.list_tools()).tools}
                res = await s.call_tool("get_rul_prediction", {"asset_id": "TH551i_002"})
                return adlar, json.loads(res.content[0].text)

    adlar, rul = asyncio.run(konus())
    assert len(adlar) == 11
    assert rul["status"] == "critical" and rul["likely_failing_component"] == "motor_winding"

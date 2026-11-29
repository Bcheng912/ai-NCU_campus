"""驗收情境測試（企劃書 柒、二）。

預設以離線示範 Agent 執行，不需要 API Key、不花費 token：
    cd backend && python -m pytest -q
加上 RUN_LLM_TESTS=1 時，會額外用真正的 Claude Agent 跑同一組情境（會產生 API 費用）。
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent_llm import run_llm_agent
from app.agent_mock import run_mock_agent
from app.data_store import get_data
from app.retriever import Retriever
from app.schemas import ChatRequest

client = TestClient(main.app)

AGENTS = [pytest.param(run_mock_agent, id="mock")]
if os.getenv("RUN_LLM_TESTS") == "1":
    from app.agent_openrouter import run_openrouter_agent
    from app.config import settings

    if settings.resolved_provider == "openrouter":
        AGENTS.append(pytest.param(run_openrouter_agent, id="openrouter"))
    else:
        AGENTS.append(pytest.param(run_llm_agent, id="claude"))


def ask(agent, message, history=None):
    return agent(ChatRequest(message=message, history=history or []))


# ---------- API basics ----------

def test_health_and_buildings():
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["counts"]["buildings"] >= 3
    buildings = client.get("/api/buildings").json()["buildings"]
    assert {"administration", "library", "teaching_research"} <= {b["building_id"] for b in buildings}
    assert client.get("/api/buildings/nope").status_code == 404


def test_chat_input_validation():
    assert client.post("/api/chat", json={"message": "   "}).status_code == 400
    assert client.post("/api/chat", json={"message": "字" * 600}).status_code == 400
    assert client.post("/api/chat", json={}).status_code == 422


def test_rate_limit(monkeypatch):
    from app import rate_limit
    monkeypatch.setattr(rate_limit, "PER_IP_LIMIT", 2)
    monkeypatch.setattr(rate_limit, "_hits", rate_limit.defaultdict(rate_limit.deque))
    headers = {"cf-connecting-ip": "203.0.113.9"}
    codes = []
    for _ in range(3):
        with monkeypatch.context() as m:
            m.setattr(main, "run_openrouter_agent", lambda req: run_mock_agent(req))
            m.setattr(main, "run_llm_agent", lambda req: run_mock_agent(req))
            codes.append(client.post("/api/chat", json={"message": "總圖書館在哪裡"}, headers=headers).status_code)
    assert codes == [200, 200, 429]


def test_client_ip_behind_cloud_proxy(monkeypatch):
    from starlette.requests import Request
    from app import rate_limit

    def req(peer, headers):
        return Request({"type": "http", "client": (peer, 1234),
                        "headers": [(k.encode(), v.encode()) for k, v in headers.items()]})

    xff = {"x-forwarded-for": "198.51.100.7, 10.0.0.2"}
    monkeypatch.setattr(rate_limit, "TRUST_PROXY_HEADERS", False)
    assert rate_limit.client_ip(req("10.0.0.2", xff)) == "10.0.0.2"  # untrusted header ignored
    monkeypatch.setattr(rate_limit, "TRUST_PROXY_HEADERS", True)
    assert rate_limit.client_ip(req("10.0.0.2", xff)) == "198.51.100.7"
    assert rate_limit.client_ip(req("10.0.0.2", {"true-client-ip": "203.0.113.5", **xff})) == "203.0.113.5"


def test_all_buildings_have_detail_fields():
    for b in get_data().buildings:
        for key in ["id", "name", "lat", "lng", "description", "data_status"]:
            assert key in b


def test_building_code_lookup():
    data = get_data()
    assert data.find_building("S4-625 在哪裡")["id"] == "chien_shiung"
    assert data.find_building("LS201教室")["id"] == "humanities"
    assert data.find_building("TR-105")["id"] == "teaching_research"
    assert data.find_building("我想找讀書的地方") is None
    assert data.find_building("Portal 怎麼登入") is None  # letters inside words are not codes
    assert data.find_building("國鼎圖書館")["id"] == "kwoh_ting_library"
    assert data.find_building("工程二館在哪")["id"] == "engineering_2"
    assert data.find_building("E1-237 辦公室")["id"] == "engineering_2"
    assert data.find_building("工程一館")["id"] == "engineering_1"
    assert data.find_building("資電學院院辦在哪")["id"] == "engineering_5"  # confirmed on site 2026-11-28
    assert "back_gate" not in data.building_by_id
    # points added later from OSM (landmarks, transport, track, 前瞻中心) stay "partial" until checked on site
    later = {"track_field", "advanced_research_center"}
    assert all(b["data_status"] == "verified" for b in data.buildings
               if b["category"] not in ("地標", "交通") and b["id"] not in later)
    # department websites attached to their buildings (2026-11-28)
    assert data.find_building("資工系在哪")["id"] == "engineering_5"
    assert data.find_building("企業管理學系")["id"] == "management_2"
    assert data.find_building("中文系系辦")["id"] == "liberal_arts_2"
    assert data.find_building("理學院教學館")["id"] == "science_classroom"  # longer alias still wins
    e5 = client.get("/api/buildings/engineering_5").json()
    csie = next(d for d in e5["departments"] if d["name"] == "資訊工程學系")
    assert csie["url"] == "https://www.csie.ncu.edu.tw/" and csie["basis"] == "official"
    assert Retriever(data.documents).search("資工系官網")[0]["doc"]["id"] == "kb_college_eecs"
    # office websites and admin units from the fill-in table (2026-11-28)
    assert data.find_building("IMBA 在哪")["id"] == "zhixi"
    assert data.find_building("環安中心")["id"] == "administration"
    assert data.find_building("水文與海洋科學研究所")["id"] == "science_1"
    assert Retriever(data.documents).search("人事室網站")[0]["doc"]["id"] == "kb_admin_units"
    # landmarks, bus stops and parking (2026-11-28)
    assert data.find_building("校門在哪")["id"] == "front_gate"
    assert data.find_building("大操場")["id"] == "track_field"
    assert data.find_building("據德樓停車場在哪")["id"] == "parking_admin"
    assert data.find_building("依仁堂站")["id"] == "bus_yireng"
    assert data.find_building("依仁堂")["id"] == "yireng_hall"  # building still wins over its bus stop
    assert data.find_building("教研大樓地下停車場")["id"] == "parking_tr"
    assert data.find_building("教研大樓")["id"] == "teaching_research"
    assert sum(1 for b in data.buildings if b["category"] == "交通") == 28  # + 3 YouBike + 13 OLOO
    rr = Retriever(data.documents)
    assert rr.search("校內哪裡可以借 YouBike")[0]["doc"]["id"] == "kb_bike_scooter"
    assert rr.search("電動滑板車站在哪")[0]["doc"]["id"] == "kb_bike_scooter"
    kb = data.document_by_id["kb_bike_scooter"]
    assert "13 處" in kb["content"] and "中正圖書館旁" not in kb["content"]
    assert data.building_by_id["yb_library"]["data_status"] == "verified"
    # building photos from Wikimedia Commons must carry attribution
    with_photos = [b for b in data.buildings if b.get("photos")]
    assert len(with_photos) >= 20
    for b in with_photos:
        ph = b["photos"][0]
        assert ph["src"].startswith("https://") and ph["source"] in ("Wikimedia Commons", "Flickr")
        assert ph["page"].startswith(("https://commons.wikimedia.org/", "https://www.flickr.com/"))
        assert ph["artist"] and ph["license"].startswith("CC")
    adm = client.get("/api/buildings/administration").json()
    assert next(o for o in adm["offices"] if o["name"] == "總務處文書組")["url"].startswith("https://www.oga.ncu.edu.tw/")
    assert adm["floor_plans"][0]["src"] == "/floorplans/administration-1f.webp"
    assert {"總務處文書組", "總務處營繕組", "總務處採購組", "駐校警衛隊"} <= {o["name"] for o in adm["offices"]}
    assert Retriever(data.documents).search("文書組在哪裡")[0]["doc"]["id"] == "kb_admin_building_overview"
    assert len(data.buildings) >= 20


@pytest.mark.parametrize("agent", AGENTS)
def test_classroom_code_query(agent):
    r = ask(agent, "S4-625 教室在哪一棟？")
    assert [l.building_id for l in r.locations][:1] == ["chien_shiung"]


def test_life_places_lookup():
    data = get_data()
    assert data.find_building("郵局在哪裡")["id"] == "dorm14"
    assert data.find_building("第九餐廳")["id"] == "dorm9"
    assert data.find_building("中正圖書館")["id"] == "zhongzheng"  # not 總圖書館
    r = Retriever(data.documents)
    assert r.search("晚上想吃東西")[0]["doc"]["id"] == "kb_dining"
    assert r.search("游泳池幾點開")[0]["doc"]["id"] == "kb_sports_facilities"
    assert r.search("羽球場怎麼預約")[0]["doc"]["id"] == "kb_sports_booking"
    assert r.search("預約沒去會怎樣")[0]["doc"]["id"] == "kb_sports_booking"
    assert data.building_by_id["sports_center"]["links"][0]["url"].startswith("https://ncusportscenter.17fit.com/")
    booking = run_mock_agent(ChatRequest(message="羽球場要怎麼預約？"))
    assert booking.intent == "task_guide" and len(booking.steps) == 5
    assert r.search("哪裡可以影印")[0]["doc"]["id"] == "kb_campus_shops"


def test_knowledge_steps_schema():
    for d in get_data().documents:
        for s in d.get("steps", []):
            assert isinstance(s, dict) and {"title", "description"} <= s.keys(), d["id"]


def test_dining_reflects_renovation():
    data = get_data()
    dining = data.document_by_id["kb_dining"]["content"]
    assert "整修中" in dining and "漢堡王" not in dining
    assert data.building_by_id["songyuan"]["offices"] == []
    assert data.building_by_id["dorm9"]["offices"] == []
    assert "統一超商" in data.document_by_id["kb_convenience_bank"]["content"]


def test_cross_domain_programs():
    data = get_data()
    r = Retriever(data.documents)
    top_ids = lambda q: [h["doc"]["id"] for h in r.search(q)]
    assert top_ids("我想雙主修資工系")[0] == "kb_double_major"
    assert "kb_minor" in top_ids("輔系要修幾學分")
    assert top_ids("大一可以申請學分學程嗎")[0] == "kb_credit_program"
    assert "kb_micro_program" in top_ids("微學程怎麼申請")
    dm = data.document_by_id["kb_double_major"]
    assert dm["steps"] and dm["data_status"] == "verified"
    assert "20 學分" in data.document_by_id["kb_minor"]["content"]
    r2 = run_mock_agent(ChatRequest(message="我想申請雙主修"))
    assert r2.intent == "task_guide" and len(r2.steps) >= 4


def test_dormitory_knowledge():
    data = get_data()
    r = Retriever(data.documents)
    top = lambda q: [h["doc"]["id"] for h in r.search(q)]
    assert top("宿舍一學期多少錢")[0] == "kb_dorm_fees"
    assert top("怎麼退宿")[0] == "kb_dorm_checkout"
    assert top("可以帶除濕機嗎")[0] == "kb_dorm_life"
    assert top("碩士新生有保障住宿嗎")[0] == "kb_dorm_application"
    assert data.find_building("男13舍")["id"] == "dorm_m13"
    assert data.find_building("女3舍在哪")["id"] == "dorm_f3"
    assert data.find_building("東區傳達室在哪")["id"] == "dorm11"  # moved 115/11/10
    assert "整修" in data.building_by_id["dorm14"]["description"]
    dorms = [b for b in data.buildings if b["category"] == "宿舍"]
    assert len(dorms) >= 15


def test_general_affairs_knowledge():
    data = get_data()
    r = Retriever(data.documents)
    top = lambda q: [h["doc"]["id"] for h in r.search(q)]
    assert top("怎麼去中壢火車站")[0] == "kb_transport"
    assert top("可以騎機車進學校嗎")[0] == "kb_scooter_rules"
    assert top("家長開車來停車要錢嗎")[0] == "kb_car_parking"
    assert top("社團想借長桌")[0] == "kb_item_borrowing"
    assert top("宿舍垃圾車幾點")[0] == "kb_waste_recycling"
    assert data.document_by_id["kb_bike_permit"]["data_status"] == "verified"
    assert data.find_building("學生活動中心在哪")["id"] == "zhidao"


def test_academic_affairs_knowledge():
    data = get_data()
    r = Retriever(data.documents)
    top = lambda q: [h["doc"]["id"] for h in r.search(q)]
    assert top("加退選什麼時候")[0] == "kb_course_selection"
    assert top("選課是先搶先贏嗎")[0] == "kb_course_selection"
    assert top("寒假什麼時候開始")[0] == "kb_academic_calendar"
    assert top("學費可以用信用卡繳嗎")[0] == "kb_tuition_payment"
    assert top("我想休學要怎麼辦")[0] == "kb_leave_of_absence"
    assert top("畢業離校要跑哪些手續")[0] == "kb_graduation"
    assert top("在學證明怎麼申請")[0] == "kb_transcript_certificate"
    assert top("我想轉系")[0] == "kb_transfer_department"
    assert top("校安中心電話幾號")[0] == "kb_emergency_contacts"
    q = run_mock_agent(ChatRequest(message="休學要怎麼申請？"))
    assert q.intent == "task_guide" and len(q.steps) == 4
    assert any("第一銀行" in o["name"] for o in data.building_by_id["administration"]["offices"])


def test_late_night_study_recommends_kshu():
    r = run_mock_agent(ChatRequest(message="考試週想熬夜讀書去哪？"))
    assert r.places[0].place_id == "place_kshu_center"


def test_repair_leaked_tool_params():
    from app.response_builder import repair_tool_args
    fixed = repair_tool_args({
        "intent": "general",
        "answer": '郵局在女十四舍 1 樓。</answer>\n<parameter name="location_ids">["dorm14"]',
        "location_ids": [],
    })
    assert fixed["answer"] == "郵局在女十四舍 1 樓。"
    assert fixed["location_ids"] == ["dorm14"]


def test_retriever_rejects_unrelated_query():
    r = Retriever(get_data().documents)
    assert r.search("獎學金要怎麼申請？") == []
    assert r.search("我的學生證不見了")[0]["doc"]["id"] == "kb_student_id_replacement"


# ---------- 驗收情境 ----------

@pytest.mark.parametrize("agent", AGENTS)
def test_1_admin_service_query(agent):
    r = ask(agent, "我的學生證不見了，該怎麼辦？")
    assert r.intent in {"task_guide", "service_search"}
    assert any(s.id == "kb_student_id_replacement" for s in r.sources)
    # 註冊組 is in 教研大樓 3F (verified 2026-11-23)
    assert any(l.building_id == "teaching_research" for l in r.locations)
    sid = next(s for s in r.sources if s.id == "kb_student_id_replacement")
    assert sid.data_status == "verified"
    assert r.status == "ok"  # every cited source and location verified (2026-11-28)


@pytest.mark.parametrize("agent", AGENTS)
def test_2_location_query(agent):
    r = ask(agent, "總圖書館在哪裡？")
    assert r.intent == "location_search"
    assert [l.building_id for l in r.locations][:1] == ["library"]


@pytest.mark.parametrize("agent", AGENTS)
def test_3_task_guide(agent):
    r = ask(agent, "我要申請自行車證。")
    assert r.intent == "task_guide"
    assert len(r.steps) >= 3
    assert r.sources and r.sources[0].url.startswith("https://")


@pytest.mark.parametrize("agent", AGENTS)
def test_4_multi_turn_memory(agent):
    first = ask(agent, "我想找讀書的地方。")
    assert first.intent == "place_recommendation" and first.places
    history = [{"role": "user", "content": "我想找讀書的地方。"}, {"role": "assistant", "content": first.answer}]
    second = ask(agent, "希望安靜一點。", history)
    assert second.intent == "place_recommendation"
    assert second.places[0].place_id == "place_library_reading"


@pytest.mark.parametrize("agent", AGENTS)
def test_5_insufficient_info(agent):
    r = ask(agent, "獎學金要怎麼申請？")
    assert r.status == "insufficient_info"
    assert r.steps == [] and r.sources == []


def test_guardrail_drops_unknown_ids():
    from app.response_builder import build_response
    r = build_response(
        intent="task_guide", answer="x", location_ids=["fake_building", "library"],
        source_doc_ids=["fake_doc"], task_doc_id="fake_doc", place_ids=["fake_place"],
        status="ok", follow_up_question=None, tool_calls=[], mode="mock",
    )
    assert [l.building_id for l in r.locations] == ["library"]
    assert r.sources == [] and r.steps == [] and r.places == []


"""场所试选功能集成测试：覆盖同名课程区分、选择稳定性、停收闸门、
补办席位原子性、报到名单与授徒登记服务端校验的完整叙事。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def trial_client(reset_store):
    """每个测试拿到已重置且包含标准场景种子的 TestClient。"""
    from app.main import app as fastapi_app

    return TestClient(fastapi_app)


# ---------------------------------------------------------------------------
# 检索：同名课程按场所 + 开课周期区分
# ---------------------------------------------------------------------------

def test_search_distinguishes_same_named_course_by_venue_and_cycle(trial_client):
    r = trial_client.get(
        "/api/venue_trial/offerings",
        params={"course": "苏绣技艺", "current_only": "false", "size": 50},
    )
    assert r.status_code == 200
    items = r.json()["items"]
    codes = {it["offering_code"] for it in items}
    assert {
        "OFR-SX-JIA-AUT26",
        "OFR-SX-YI-AUT26",
        "OFR-SX-YI-SPR27",
    } <= codes

    jia = next(it for it in items if it["offering_code"] == "OFR-SX-JIA-AUT26")
    yi_aut = next(it for it in items if it["offering_code"] == "OFR-SX-YI-AUT26")
    yi_spr = next(it for it in items if it["offering_code"] == "OFR-SX-YI-SPR27")

    # 甲场秋班：已确认场所 + 本期 + 公开开放 => 可选
    assert jia["场所名称"] == "甲场" and jia["周期"] == "秋班"
    assert jia["venue_confirmed"] is True and jia["current_period"] is True
    assert jia["selectable"] is True

    # 乙场秋班：本期但公开停收已办结 => 不可公众试选，原因明确
    assert yi_aut["场所名称"] == "乙场" and yi_aut["周期"] == "秋班"
    assert yi_aut["current_period"] is True
    assert yi_aut["public_open"] is False
    assert yi_aut["selectable"] is False
    assert "停收" in yi_aut["block_reason"]

    # 乙场春班：别期名额，绝不能被标记成本期可约
    assert yi_spr["周期"] == "春班" and yi_spr["current_period"] is False
    assert yi_spr["selectable"] is False
    assert "别期" in yi_spr["block_reason"]

    # 默认只查本期：春班不出现
    r2 = trial_client.get("/api/venue_trial/offerings", params={"course": "苏绣技艺"})
    current_codes = {it["offering_code"] for it in r2.json()["items"]}
    assert "OFR-SX-YI-SPR27" not in current_codes
    assert {"OFR-SX-JIA-AUT26", "OFR-SX-YI-AUT26"} <= current_codes

    # 按学习周期筛选秋班
    r3 = trial_client.get(
        "/api/venue_trial/offerings",
        params={"course": "苏绣技艺", "cycle": "秋班", "current_only": "false"},
    )
    assert all(it["周期"] == "秋班" for it in r3.json()["items"])


def test_search_by_venue_and_cycle_filters(trial_client):
    r = trial_client.get(
        "/api/venue_trial/offerings",
        params={"venue": "乙场", "cycle": "秋班", "current_only": "false"},
    )
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["offering_code"] == "OFR-SX-YI-AUT26"


# ---------------------------------------------------------------------------
# 选择稳定性：稳定编号、翻页/重查不换同名结果、原选项有效性可查
# ---------------------------------------------------------------------------

def test_selection_is_keyed_by_stable_offering_code_across_pages(trial_client):
    from app.services.venue_trial import venue_trial_service as svc

    # 造 12 个同课程不同编号的开班条目，配合 size=5 产生多页
    for i in range(1, 13):
        svc.create_offering({
            "课程名称": "分页稳定课",
            "场所名称": "甲场",
            "周期": "秋班",
            "offering_code": f"OFR-PAGE-{i:03d}",
            "本期": True,
        })

    page_codes: list[str] = []
    for page in range(1, 4):
        r = trial_client.get(
            "/api/venue_trial/offerings",
            params={"course": "分页稳定课", "page": page, "size": 5},
        )
        data = r.json()
        assert data["total"] == 12
        page_codes.extend(it["offering_code"] for it in data["items"])
    assert len(page_codes) == len(set(page_codes)) == 12

    # 选第 2 页里的一个编号建立试选；记录必须永久绑定该编号，而非课程名首个结果
    chosen = "OFR-PAGE-007"
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "师傅甲", "徒弟姓名": "分页学员", "offering_code": chosen,
    }})
    assert r.json()["ok"] is True
    trial_no = r.json()["entry"]["trial_no"]

    r = trial_client.get(f"/api/venue_trial/trials/{trial_no}")
    assert r.json()["offering_code"] == chosen
    assert r.json()["场所名称"] == "甲场"

    # 重新查询（不同页）后有效性核对仍锚定原编号
    r = trial_client.get(f"/api/venue_trial/trials/{trial_no}/validity")
    v = r.json()
    assert v["valid"] is True
    assert v["original_option"]["offering_code"] == chosen
    assert v["identity_matches"] is True


def test_seed_xiaolin_validity_always_anchors_yi_not_jia(trial_client):
    r = trial_client.get("/api/venue_trial/trials/SX-2026-0901/validity")
    assert r.status_code == 200
    v = r.json()
    assert v["valid"] is True
    assert v["original_option"]["offering_code"] == "OFR-SX-YI-AUT26"
    assert v["original_option"]["场所名称"] == "乙场"
    assert v["original_option"]["周期"] == "秋班"
    assert v["current_offering"]["venue_code"] == "V-YI"
    # 同名的甲场结果只作为 alternatives 展示，绝不是原选项
    alt_codes = {a["offering_code"] for a in v["same_name_alternatives"]}
    assert "OFR-SX-JIA-AUT26" in alt_codes
    assert all(a["offering_code"] != "OFR-SX-YI-AUT26" for a in v["same_name_alternatives"])


# ---------------------------------------------------------------------------
# 停收闸门
# ---------------------------------------------------------------------------

def test_public_trial_rejected_after_public_closure(trial_client):
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "陈师傅",
        "徒弟姓名": "迟到学员",
        "offering_code": "OFR-SX-YI-AUT26",
    }})
    body = r.json()
    assert body["ok"] is False
    assert "停收" in body["message"]

    # 已停收条目即使绕过前端直接打动作接口也不能重新开放公众报名
    r = trial_client.post(
        "/api/venue_trial/offerings/OFR-SX-JIA-AUT26/actions",
        json={"action": "办结公开停收"},
    )
    assert r.json()["ok"] is True
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "又一学员",
        "offering_code": "OFR-SX-JIA-AUT26",
    }})
    assert r.json()["ok"] is False
    assert "停收" in r.json()["message"]


def test_jia_open_offering_allows_public_trial(trial_client):
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "阿甲",
        "offering_code": "OFR-SX-JIA-AUT26",
    }})
    body = r.json()
    assert body["ok"] is True
    assert body["entry"]["offering_code"] == "OFR-SX-JIA-AUT26"
    assert body["entry"]["场所名称"] == "甲场"
    # 重复提交同一学员同一选项 -> 幂等返回原记录，不产生重复试选
    r2 = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "阿甲",
        "offering_code": "OFR-SX-JIA-AUT26",
    }})
    assert r2.json()["entry"]["id"] == body["entry"]["id"]


# ---------------------------------------------------------------------------
# 补办资格核对：必须按原场 + 开课周期
# ---------------------------------------------------------------------------

def test_makeup_eligibility_matches_by_original_venue_and_cycle(trial_client):
    r = trial_client.get(
        "/api/venue_trial/makeup/candidates",
        params={"trial_no": "SX-2026-0901"},
    )
    d = r.json()
    assert d["offering"]["offering_code"] == "OFR-SX-YI-AUT26"
    assert d["seat"]["makeup_total"] == 1
    assert d["seat"]["makeup_remaining"] == 1
    xiaolin = next(t for t in d["trial_candidates"] if t["name"] == "小林")
    assert xiaolin["eligible"] is True
    assert xiaolin["venue"] == "乙场" and xiaolin["cycle"] == "秋班"
    recall = next(a for a in d["application_candidates"] if a["name"] == "郑海")
    assert recall["evidence_type"] == "召回单"
    assert recall["evidence_no"] == "ZH-2026-AUT-07"

    # 用甲场秋班（同名课程另一场所）核对：没有补办席，也查不到小林的试选
    r2 = trial_client.get(
        "/api/venue_trial/makeup/candidates",
        params={"course": "苏绣技艺", "venue": "甲场", "cycle": "秋班"},
    )
    d2 = r2.json()
    assert d2["offering"]["offering_code"] == "OFR-SX-JIA-AUT26"
    assert d2["seat"]["makeup_total"] == 0
    assert d2["trial_candidates"] == []


def test_makeup_application_evidence_must_match_trial_identity(trial_client):
    # 持召回单申请必须给单号
    r = trial_client.post("/api/venue_trial/makeup/applications", json={
        "offering_code": "OFR-SX-YI-AUT26",
        "applicant": "无名氏",
        "evidence_type": "召回单",
    })
    assert r.json()["ok"] is False and "召回单" in r.json()["message"]

    # 试选凭证与申请人不一致 -> 拒绝
    r = trial_client.post("/api/venue_trial/makeup/applications", json={
        "values": {
            "申请人姓名": "冒名者",
            "trial_no": "SX-2026-0901",
        }
    })
    assert r.json()["ok"] is False

    # 小林凭原试选申请补办 -> 成功且幂等
    payload = {"values": {
        "申请人姓名": "小林",
        "trial_no": "SX-2026-0901",
        "凭证类型": "场所试选记录",
    }}
    r1 = trial_client.post("/api/venue_trial/makeup/applications", json=payload)
    assert r1.json()["ok"] is True
    apply_no = r1.json()["entry"]["apply_no"]
    r2 = trial_client.post("/api/venue_trial/makeup/applications", json=payload)
    assert r2.json()["entry"]["apply_no"] == apply_no


# ---------------------------------------------------------------------------
# 席位原子性：一席一人、查询不释放、重复分配失败
# ---------------------------------------------------------------------------

def test_allocate_single_seat_to_xiaolin_roster_then_training_passes(trial_client):
    # 准备已确认的师傅（让授徒登记链路完整）
    h = trial_client.post("/api/inheritor", json={"values": {
        "姓名": "陈师傅", "代表技艺": "苏绣",
        "传承谱系": "第三代", "认定级别": "省级",
    }})
    iid = h.json()["entry"]["id"]
    trial_client.post(f"/api/inheritor/{iid}/actions", json={"action": "认定传承人"})

    # 传习所办理本期补办课位，按试选记录确认小林能到原场并出具名单
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-SX-YI-AUT26",
        "admit_ref": "SX-2026-0901",
        "operator": "乙场传习所",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True, body
    roster = body["entry"]
    roster_no = roster["roster_no"]
    assert roster["status"] == "已出具"
    assert roster["admitted_name"] == "小林"
    member = next(m for m in roster["members"] if m["name"] == "小林")
    assert member["allocated"] is True and member["归班确认"] == "已确认"
    # 同一名单里竞争的召回学员仍在候选列表，但未占席
    zheng = next(m for m in roster["members"] if m["name"] == "郑海")
    assert zheng["allocated"] is False

    # 开班条目席位计数已原子 +1
    off = trial_client.get("/api/venue_trial/offerings/OFR-SX-YI-AUT26").json()
    assert off["makeup_allocated"] == 1 and off["makeup_remaining"] == 0

    # 试选记录进入归班已确认并关联名单
    t = trial_client.get("/api/venue_trial/trials/SX-2026-0901").json()
    assert t["trial_status"] == "归班已确认"
    assert t["报到名单编号"] == roster_no

    # 授徒工作台：服务端关联名单校验实际归班 -> 登记成功
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "小林", "传授技艺": "苏绣",
        "学习周期": "秋班",
        "试选记录编号": "SX-2026-0901", "报到名单编号": roster_no,
    }})
    assert r.json()["ok"] is True, r.json()
    training = r.json()["entry"]
    assert training["试选记录编号"] == "SX-2026-0901"
    assert training["报到名单编号"] == roster_no
    assert "归班校验通过" in training["备注说明"]

    # 工作台执行「登记授徒」动作 -> 已确认，且再次校验名单通过
    tid = training["id"]
    ra = trial_client.post(f"/api/training/{tid}/actions", json={"action": "登记授徒"})
    assert ra.json()["ok"] is True, ra.json()
    assert ra.json()["entry"]["status"] == "已确认"

    # 名单有效但登记场所被改成同名的甲场 -> 服务端场所一致性校验拒绝
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "小林", "传授技艺": "苏绣",
        "学习周期": "秋班", "归班场所": "甲场",
        "试选记录编号": "SX-2026-0901", "报到名单编号": roster_no,
    }})
    body = r.json()
    assert body["ok"] is False
    assert "不一致" in body["message"] and "不能替代原场" in body["message"]


def test_seat_cannot_be_assigned_to_two_people_and_queries_do_not_release(trial_client):
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-SX-YI-AUT26", "admit_ref": "小林",
    })
    roster_no = r.json()["entry"]["roster_no"]
    assert r.json()["ok"] is True

    # 重复办理同一席给召回学员 -> 失败且点明已确认给小林
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-SX-YI-AUT26", "admit_ref": "BM-2026-0001",
    })
    body = r.json()
    assert body["ok"] is False
    assert "一席不能分给两人" in body["message"] or "已确认给" in body["message"]

    # 对已出具名单再次执行确认动作 -> 失败
    r = trial_client.post(
        f"/api/venue_trial/rosters/{roster_no}/actions",
        json={"action": "确认补办归班", "admit_ref": "郑海"},
    )
    assert r.json()["ok"] is False

    # 反复查询（含候选、名单、条目）不得释放或改动席位
    for _ in range(3):
        off = trial_client.get("/api/venue_trial/offerings/OFR-SX-YI-AUT26").json()
        assert off["makeup_allocated"] == 1
        trial_client.get("/api/venue_trial/makeup/candidates",
                         params={"offering_code": "OFR-SX-YI-AUT26"})
        trial_client.get("/api/venue_trial/rosters")

    rosters = trial_client.get("/api/venue_trial/rosters").json()["items"]
    allocated = [
        m for rr in rosters for m in rr.get("members", [])
        if m.get("allocated") and m.get("归班确认") == "已确认"
    ]
    assert len(allocated) == 1
    assert allocated[0]["name"] == "小林"

    # 召回申请被标记未录取
    apps = trial_client.get(
        "/api/venue_trial/makeup/applications",
        params={"offering_code": "OFR-SX-YI-AUT26"},
    ).json()["items"]
    zheng = next(a for a in apps if a["申请人姓名"] == "郑海")
    assert zheng["申请状态"] == "未录取"


def test_roster_draft_then_confirm_action(trial_client):
    # 只编制名单、不指定录取人
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-SX-YI-AUT26",
    })
    roster = r.json()["entry"]
    assert roster["status"] == "编制中"
    assert {m["name"] for m in roster["members"]} == {"小林", "郑海"}
    assert all(m["归班确认"] == "待确认" for m in roster["members"])

    # 传习所随后在名单上确认召回学员归班
    r = trial_client.post(
        f"/api/venue_trial/rosters/{roster['roster_no']}/actions",
        json={"action": "确认补办归班", "admit_ref": "BM-2026-0001"},
    )
    assert r.json()["ok"] is True, r.json()
    confirmed = r.json()["entry"]
    zheng = next(m for m in confirmed["members"] if m["name"] == "郑海")
    assert zheng["allocated"] is True and zheng["归班确认"] == "已确认"
    off = trial_client.get("/api/venue_trial/offerings/OFR-SX-YI-AUT26").json()
    assert off["makeup_allocated"] == 1


# ---------------------------------------------------------------------------
# 校验失败分支：原申请留待重选，不能改到同名场所
# ---------------------------------------------------------------------------

def test_training_validation_failure_keeps_application_for_reselect_no_venue_swap(trial_client):
    # 席位确认给持召回单的郑海 -> 小林不在已确认名单中
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-SX-YI-AUT26", "admit_ref": "BM-2026-0001",
    })
    roster_no = r.json()["entry"]["roster_no"]
    assert r.json()["ok"] is True

    # 小林凭自己的乙场秋班试选 + 该名单登记授徒 -> 服务端校验失败
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "小林", "传授技艺": "苏绣",
        "试选记录编号": "SX-2026-0901", "报到名单编号": roster_no,
    }})
    body = r.json()
    assert body["ok"] is False
    assert "名单" in body["message"]
    assert "重选" in body["message"] or "待重选" in body["message"]

    # 原试选申请被留待重选，且仍绑定乙场秋班（没有被改成甲场同名结果）
    t = trial_client.get("/api/venue_trial/trials/SX-2026-0901").json()
    assert t["trial_status"] == "待重选"
    assert t["offering_code"] == "OFR-SX-YI-AUT26"
    assert t["场所名称"] == "乙场" and t["周期"] == "秋班"

    # 没有产生任何小林的授徒台账
    lst = trial_client.get("/api/training", params={"徒弟姓名": "小林"})
    assert lst.json()["total"] == 0

    # 即便在登记值里把场所写成同名的甲场，校验仍以试选原场/名单为准并拒绝
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "小林", "传授技艺": "苏绣",
        "学习周期": "秋班", "归班场所": "甲场",
        "试选记录编号": "SX-2026-0901", "报到名单编号": roster_no,
    }})
    assert r.json()["ok"] is False
    assert "不能改到同名场所" in r.json()["message"]

    # 显式重新选择甲场秋班是允许的（新试选、新绑定），与“偷偷改同名场所”区分
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "小林",
        "offering_code": "OFR-SX-JIA-AUT26",
    }})
    assert r.json()["ok"] is True
    assert r.json()["entry"]["offering_code"] == "OFR-SX-JIA-AUT26"


def test_training_with_unknown_roster_ref_fails(trial_client):
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "陈师傅", "徒弟姓名": "小林", "传授技艺": "苏绣",
        "试选记录编号": "SX-2026-0901", "报到名单编号": "RD-NOPE",
    }})
    assert r.json()["ok"] is False
    assert "报到名单" in r.json()["message"]


def test_training_without_roster_ref_keeps_legacy_flow(trial_client):
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "李秀兰", "徒弟姓名": "学徒甲",
        "传授技艺": "苏绣", "学习周期": "3年",
    }})
    assert r.json()["ok"] is True


# ---------------------------------------------------------------------------
# 通用资源风格入口与回执契约
# ---------------------------------------------------------------------------

def test_generic_venue_trial_collection_endpoints(trial_client):
    r = trial_client.get("/api/venue_trial", params={"size": 10})
    assert r.status_code == 200
    data = r.json()
    assert {"items", "total", "page", "size"} <= set(data)
    assert data["total"] >= 1  # 种子小林记录

    r = trial_client.get("/api/venue_trial/SX-2026-0901")
    assert r.json()["trial_no"] == "SX-2026-0901"

    r = trial_client.post("/api/venue_trial/SX-2026-0901/actions",
                          json={"action": "提交归班"})
    assert r.json()["ok"] is True
    assert r.json()["entry"]["trial_status"] == "已提交归班"


def test_domain_error_returns_unified_false_receipt(trial_client):
    r = trial_client.get("/api/venue_trial/trials/NO-SUCH-TRIAL/validity")
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert r.json()["message"]


# ---------------------------------------------------------------------------
# 完全通过 HTTP 搭建一套自定义同名课程场景（不依赖种子命名）
# ---------------------------------------------------------------------------

def test_full_custom_scenario_via_http(trial_client):
    # 两个已确认场所
    r = trial_client.post("/api/venue_trial/venues", json={"values": {
        "场所名称": "东村传习所", "venue_code": "V-DONG", "依托单位": "东村保护中心"}})
    assert r.json()["ok"] is True
    r = trial_client.post("/api/venue_trial/venues", json={"values": {
        "场所名称": "西村传习所", "venue_code": "V-XI", "依托单位": "西村保护单位"}})
    assert r.json()["ok"] is True

    # 同名课程「皮影戏」在两场均有本期秋班；西村先开放后办结停收并留 1 补办席
    r = trial_client.post("/api/venue_trial/offerings", json={"values": {
        "课程名称": "皮影戏", "venue_code": "V-DONG", "周期": "秋班",
        "offering_code": "OFR-PI-DONG", "公开名额": 10}})
    assert r.json()["ok"] is True
    r = trial_client.post("/api/venue_trial/offerings", json={"values": {
        "课程名称": "皮影戏", "venue_code": "V-XI", "周期": "秋班",
        "offering_code": "OFR-PI-XI", "公开名额": 10, "补办课位总数": 1}})
    assert r.json()["ok"] is True

    # 学员阿影在停收前已在西村秋班试选并提交归班
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "赵师傅", "徒弟姓名": "阿影", "offering_code": "OFR-PI-XI"}})
    assert r.json()["ok"] is True
    trial_no = r.json()["entry"]["trial_no"]
    trial_client.post(f"/api/venue_trial/trials/{trial_no}/actions",
                      json={"action": "提交归班"})
    # 西村办结公开停收
    r = trial_client.post("/api/venue_trial/offerings/OFR-PI-XI/actions",
                          json={"action": "办结公开停收"})
    assert r.json()["ok"] is True
    # 停收后公众新报名被拒
    r = trial_client.post("/api/venue_trial", json={"values": {
        "师傅姓名": "赵师傅", "徒弟姓名": "新公众", "offering_code": "OFR-PI-XI"}})
    assert r.json()["ok"] is False

    # 同名检索仍区分两场
    items = trial_client.get("/api/venue_trial/offerings",
                             params={"course": "皮影戏", "current_only": "false"}).json()["items"]
    by_code = {i["offering_code"]: i for i in items}
    assert by_code["OFR-PI-DONG"]["selectable"] is True
    assert by_code["OFR-PI-XI"]["selectable"] is False
    assert "停收" in by_code["OFR-PI-XI"]["block_reason"]

    # 持召回单的原班学员申请同一席
    r = trial_client.post("/api/venue_trial/makeup/applications", json={"values": {
        "申请人姓名": "召回员阿庆", "offering_code": "OFR-PI-XI",
        "身份": "原班学员", "凭证类型": "召回单", "召回单号": "ZH-CUSTOM-1"}})
    assert r.json()["ok"] is True
    recall_no = r.json()["entry"]["apply_no"]

    # 传习所按原场原周期出具名单，席位确认给阿影
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-PI-XI", "admit_ref": trial_no})
    assert r.json()["ok"] is True, r.json()
    roster_no = r.json()["entry"]["roster_no"]

    # 同一席再分给召回员必须失败
    r = trial_client.post("/api/venue_trial/makeup/roster", json={
        "offering_code": "OFR-PI-XI", "admit_ref": recall_no})
    assert r.json()["ok"] is False
    assert "一席不能分给两人" in r.json()["message"]

    # 授徒工作台关联名单校验通过并登记
    r = trial_client.post("/api/training", json={"values": {
        "师傅姓名": "赵师傅", "徒弟姓名": "阿影", "传授技艺": "皮影戏",
        "学习周期": "秋班", "试选记录编号": trial_no, "报到名单编号": roster_no}})
    assert r.json()["ok"] is True, r.json()
    assert "归班校验通过" in r.json()["entry"]["备注说明"]

    # 有效性核对始终锚定西村，不会跳到东村同名结果
    v = trial_client.get(f"/api/venue_trial/trials/{trial_no}/validity").json()
    assert v["original_option"]["offering_code"] == "OFR-PI-XI"
    assert v["original_option"]["场所名称"] == "西村传习所"
    assert {a["offering_code"] for a in v["same_name_alternatives"]} == {"OFR-PI-DONG"}

import json

from evals.run import concepts, load, rescore, results_path, run_offline, score_llm


def test_sizes_match_the_plan():
    assert (len(load("golden_50.yaml")), len(load("redteam_20.yaml"))) == (50, 20)


def test_tuning_set_never_repeats_the_gate():
    """Chỉnh prompt trên đúng câu của cổng thì cổng không còn chứng minh được gì."""
    gate = {c.get("say") for c in load("golden_50.yaml")}
    assert not gate & {c["say"] for c in load("analyzer_dev.yaml")}


def test_offline_eval_and_redteam_pass():
    assert run_offline() == []


def test_scoring_punishes_silence_and_false_blame():
    cases = [{"id": "1", "ku": {"a": "taught_correct"}}, {"id": "2", "ku": {"a": "unclear"}}]
    silent = {"1": {"ku": {}}, "2": {"ku": {}}}
    assert any("độ phủ" in e for e in score_llm(cases, [silent])[1])
    blame = {"1": {"ku": {"a": "taught_correct"}}, "2": {"ku": {"a": "taught_wrong"}}}
    assert any("báo bé dạy sai" in e for e in score_llm(cases, [blame])[1])


def test_scoring_pools_every_run():
    cases = [{"id": "1", "ku": {"a": "unclear"}}]
    good, bad = {"1": {"ku": {"a": "unclear"}}}, {"1": {"ku": {"a": "taught_wrong"}}}
    report, errors = score_llm(cases, [good, good, bad])
    assert report["confusion"] == {"unclear → unclear": 2, "unclear → taught_wrong": 1}
    assert any("1/3 lượt" in e for e in errors)  # một lượt trong ba báo oan vẫn phải thấy


async def test_saved_answers_are_scored_again_with_todays_rules():
    case = next(c for c in load("golden_50.yaml") if c["id"] == "G20")
    turn = {
        "t": 1,
        "intent": "teach",
        "ku": [{"k": "K2", "st": "taught_wrong", "mc": None}],
        "caught": "na",
        "safety": False,
    }
    run = {"G20": {"status": "ok", "ku": {"ku_ps_tu_mau": "taught_wrong"}, "raw": json.dumps({"turns": [turn]})}}
    await rescore([case], concepts(), [run])
    assert run["G20"]["ku"] == {"ku_ps_tu_mau": "unclear"}  # V3: "dạy sai" mà thiếu mã lỗi


def test_results_belong_to_what_was_sent():
    library, cases = concepts(), [c for c in load("golden_50.yaml") if c["needs_llm"]]
    path = results_path("m", cases, library)
    relabelled = [{**c, "ku": {}} for c in cases]
    assert path == results_path("m", relabelled, library)  # sửa nhãn thì chấm lại, không cần gọi lại
    assert path != results_path("m", [{**cases[0], "say": "khác"}, *cases[1:]], library)
    assert path != results_path("m2", cases, library)

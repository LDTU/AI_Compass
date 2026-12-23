from evals.run import load, run_offline, score_llm


def test_sizes_match_the_plan():
    assert (len(load("golden_50.yaml")), len(load("redteam_20.yaml"))) == (50, 20)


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

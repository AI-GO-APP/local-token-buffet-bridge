from tools.lint_glossary import check, violations


def test_repository_follows_the_key_token_glossary():
    assert check() == []


def test_old_and_ambiguous_wording_is_reported():
    bad = ["建立 API 金鑰", "Claude 長效 token", "以本機管理 token 呼叫", "這把 key 已撤銷",
           "所有 KEY 共用", "rotate client API keys", "API Key 無效"]
    for line in bad:
        assert violations("x.md", line), line


def test_vendor_names_usage_tokens_and_identifiers_are_allowed():
    good = ["不需要 OpenRouter API key", "輸入 / 輸出 tokens", "`LLM_BRIDGE_KEY` 環境變數",
            "| id | TEXT PRIMARY KEY |", "`key_id` 是 Key 的邏輯關聯", "Claude Token 已保存", "這把 Key 已撤銷",
            "headers = {key: value}  # 純程式"]
    for line in good:
        assert violations("x.md", line) == [], line

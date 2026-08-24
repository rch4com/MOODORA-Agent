from suno_browser_agent.core.exceptions import NavigationError
from suno_browser_agent.core.result import fail
from suno_browser_agent.core.security import mask_text, mask_url


def test_mask_text_hides_emails():
    assert mask_text("user tookie@example.com failed") == "user ***@*** failed"


def test_mask_text_hides_tokenish_pairs():
    assert mask_text("token=abc123 sent") == "token=*** sent"
    assert mask_text("Cookie: session12; x") == "Cookie: ***; x"
    assert mask_text("password: hunter2") == "password: ***"


def test_mask_url_strips_query_values():
    assert (
        mask_url("https://suno.com/create?code=SECRET&s=1")
        == "https://suno.com/create?***"
    )
    assert mask_url("https://suno.com/create") == "https://suno.com/create"


def test_fail_masks_error_message():
    body = fail(
        "suno_open_browser",
        NavigationError("goto failed for a@b.com token=xyz"),
    )
    assert body["error"]["message"] == "goto failed for ***@*** token=***"


def test_mask_text_hides_bearer_tokens_with_space():
    assert (
        mask_text("Authorization: Bearer eyJhbGciOi.payload.sig sent")
        == "Authorization: Bearer *** sent"
    )


def test_mask_text_hides_api_key_variants():
    assert mask_text("api_key=SECRET1 x") == "api_key=*** x"
    assert mask_text("Api-Key: SECRET2") == "Api-Key: ***"
    assert mask_text("apikey=SECRET3") == "apikey=***"


def test_mask_url_strips_userinfo():
    assert (
        mask_url("https://user:hunter2@suno.com/create?a=1")
        == "https://suno.com/create?***"
    )
    assert mask_url("https://user@suno.com/create") == "https://suno.com/create"

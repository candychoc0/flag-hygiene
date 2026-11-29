"""A tiny fake shop backend that uses Flagsmith feature flags (demo for flag-hygiene)."""

from flagsmith import Flagsmith

flagsmith = Flagsmith(environment_key="YOUR_SERVER_KEY", api_url="http://localhost:8000/api/v1/")


def checkout_page(user_id: str) -> str:
    flags = flagsmith.get_identity_flags(user_id)

    if flags.is_feature_enabled("new_checkout"):  # ON everywhere -> old branch is dead code
        return "new one-click checkout"
    return "old 3-step checkout"


def search(query: str) -> str:
    flags = flagsmith.get_environment_flags()

    # Typo / never created in Flagsmith -> always returns the default (off)!
    if flags.is_feature_enabled("beta_search"):
        return f"AI search for {query}"
    return f"basic search for {query}"

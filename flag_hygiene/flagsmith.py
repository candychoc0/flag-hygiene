"""A tiny client for the Flagsmith Admin API (works with self-hosted Flagsmith).

Only read-only calls are used by the scanner: we never change your flags.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime


class FlagsmithError(RuntimeError):
    pass


@dataclass
class Environment:
    id: int
    name: str


@dataclass
class Feature:
    id: int
    name: str
    created_date: datetime | None
    is_archived: bool
    tag_ids: list[int]
    # environment name -> enabled?
    states: dict[str, bool] = field(default_factory=dict)
    # most recent change of the flag in any environment
    last_changed: datetime | None = None
    # number of segment overrides (a "fully on" flag with segment rules is not really fully on)
    num_segment_overrides: int = 0


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class FlagsmithClient:
    def __init__(self, api_url: str, api_key: str, timeout: float = 15.0):
        # Accept "http://host:8000", "http://host:8000/api/v1" or ".../api/v1/"
        api_url = api_url.rstrip("/")
        if not api_url.endswith("/api/v1"):
            api_url += "/api/v1"
        self.api_url = api_url
        self.api_key = api_key
        self.timeout = timeout

    # ---- HTTP -------------------------------------------------------------
    def _get(self, path: str, params: dict | None = None) -> dict | list:
        url = f"{self.api_url}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Api-Key {self.api_key}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise FlagsmithError(
                    f"Flagsmith refused the API key (HTTP {e.code}). Use an Organisation API key "
                    "(Organisation > API Access)."
                ) from e
            raise FlagsmithError(f"Flagsmith returned HTTP {e.code} for {url}") from e
        except urllib.error.URLError as e:
            raise FlagsmithError(f"Cannot reach Flagsmith at {self.api_url}: {e.reason}") from e

    def _get_all(self, path: str, params: dict | None = None) -> list[dict]:
        """Follow Flagsmith's pagination ({count, next, previous, results})."""
        params = dict(params or {})
        params.setdefault("page_size", 100)
        page = 1
        items: list[dict] = []
        while True:
            params["page"] = page
            data = self._get(path, params)
            if isinstance(data, list):  # some endpoints are not paginated
                return items + data
            items.extend(data.get("results", []))
            if not data.get("next"):
                return items
            page += 1

    # ---- Domain -----------------------------------------------------------
    def environments(self, project_id: int) -> list[Environment]:
        return [Environment(e["id"], e["name"]) for e in self._get_all("environments/", {"project": project_id})]

    def permanent_tag_ids(self, project_id: int, extra_labels: set[str]) -> set[int]:
        ids = set()
        for t in self._get_all(f"projects/{project_id}/tags/"):
            if t.get("is_permanent") or t.get("label", "").lower() in extra_labels:
                ids.add(t["id"])
        return ids

    def features(self, project_id: int) -> list[Feature]:
        features = {
            f["id"]: Feature(
                id=f["id"],
                name=f["name"],
                created_date=_parse_dt(f.get("created_date")),
                is_archived=bool(f.get("is_archived")),
                tag_ids=list(f.get("tags") or []),
                num_segment_overrides=f.get("num_segment_overrides") or 0,
            )
            for f in self._get_all(f"projects/{project_id}/features/")
        }
        for env in self.environments(project_id):
            for fs in self._get_all("features/featurestates/", {"environment": env.id}):
                # keep only the environment-level state (not identity / segment overrides)
                if fs.get("identity") or fs.get("feature_segment"):
                    continue
                feat = features.get(fs["feature"])
                if feat is None:
                    continue
                feat.states[env.name] = bool(fs.get("enabled"))
                changed = _parse_dt(fs.get("updated_at"))
                if changed and (feat.last_changed is None or changed > feat.last_changed):
                    feat.last_changed = changed
        return list(features.values())

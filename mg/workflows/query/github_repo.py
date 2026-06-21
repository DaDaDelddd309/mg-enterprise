"""GitHubRepoWorkflow - GitHub 仓库信息查询 (公开 API).

API: https://api.github.com (无需 key, 限速 60/h 匿名)
"""

# noqa: A-G01 (god module by design)


from __future__ import annotations

import json
from typing import Any
from pydantic import BaseModel, Field

from mg.workflows.base import BaseWorkflow, WorkflowContext, WorkflowStep
from mg.core.errors import ErrorCode, OperatorError


class GitHubRepoInput(BaseModel):
    owner: str = Field(description="仓库所有者")
    repo: str = Field(description="仓库名")


class GitHubRepoOutput(BaseModel):
    full_name: str
    description: str
    stars: int
    forks: int
    language: str
    created_at: str
    updated_at: str
    default_branch: str
    topics: list[str]
    homepage: str
    size_kb: int
    open_issues: int
    license: str
    url: str


class GitHubRepoWorkflow(BaseWorkflow):
    name = "github_repo"
    description = "GitHub 仓库信息 (公开 API)"
    version = "1.0.0"
    category = "query"
    stealth = 0
    cache_ttl = 3600
    max_duration = 15.0

    def define_steps(self) -> list[WorkflowStep]:
        def fetch_repo(ctx: WorkflowContext, inputs: dict[str, Any]) -> dict[str, Any]:
            import urllib.request
            owner = inputs["owner"]
            repo = inputs["repo"]
            url = f"https://api.github.com/repos/{owner}/{repo}"
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "MG_MGX/0.1.0",
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise OperatorError(
                        f"Repo not found: {owner}/{repo}",
                        code=ErrorCode.WORKFLOW_INVALID_INPUT,
                    )
                if e.code == 403:
                    raise OperatorError(
                        f"Rate limit exceeded. Try later or use token.",
                        code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    )
                raise OperatorError(
                    f"GitHub API error: {e.code}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            except Exception as e:
                raise OperatorError(
                    f"Fetch GitHub repo failed: {e}",
                    code=ErrorCode.WORKFLOW_EXECUTION_FAILED,
                    cause=e,
                )
            return data

        def format_output(
            ctx: WorkflowContext,
            fetch_repo: dict[str, Any],
            inputs: dict[str, Any],
        ) -> dict[str, Any]:
            license_info = fetch_repo.get("license") or {}
            return {
                "full_name": fetch_repo.get("full_name", ""),
                "description": fetch_repo.get("description", "") or "",
                "stars": fetch_repo.get("stargazers_count", 0),
                "forks": fetch_repo.get("forks_count", 0),
                "language": fetch_repo.get("language", "") or "",
                "created_at": fetch_repo.get("created_at", ""),
                "updated_at": fetch_repo.get("updated_at", ""),
                "default_branch": fetch_repo.get("default_branch", ""),
                "topics": fetch_repo.get("topics", []),
                "homepage": fetch_repo.get("homepage", "") or "",
                "size_kb": fetch_repo.get("size", 0),
                "open_issues": fetch_repo.get("open_issues_count", 0),
                "license": license_info.get("name", "") if isinstance(license_info, dict) else "",
                "url": fetch_repo.get("html_url", ""),
            }

        return [
            WorkflowStep(name="fetch_repo", action=fetch_repo, max_retries=2),
            WorkflowStep(name="format_output", action=format_output, depends_on=["fetch_repo"]),
        ]


__all__ = ["GitHubRepoWorkflow", "GitHubRepoInput", "GitHubRepoOutput"]

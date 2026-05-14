import hashlib
import re
from pathlib import Path
from urllib.parse import urlparse
from django.conf import settings
from git import GitCommandError, Repo
from research.models import Repository


def _repo_name(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    raw_name = Path(parsed.path.rstrip("/")).name or parsed.netloc
    return re.sub(r"\.git$", "", raw_name)


def _owner_from_url(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) >= 2:
        return parts[0]
    return ""


def _target_path(repo_url: str) -> Path:
    digest = hashlib.sha256(repo_url.encode()).hexdigest()[:12]
    return settings.REPOSITORIES_ROOT / f"{_repo_name(repo_url)}-{digest}"


def clone_repo(repo_url: str) -> Repository:
    target = _target_path(repo_url)
    repository = Repository.objects.filter(url=repo_url).first()

    if repository and Path(repository.local_path).exists():
        owner = _owner_from_url(repo_url)
        if repository.owner != owner or repository.name != _repo_name(repo_url):
            repository.owner = owner
            repository.name = _repo_name(repo_url)
            repository.save(update_fields=["owner", "name"])
        return repository

    settings.REPOSITORIES_ROOT.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        try:
            Repo.clone_from(repo_url, target, env={"GIT_TERMINAL_PROMPT": "0"})
        except GitCommandError as e:
            raise Exception("Unable to clone repository. Check the URL and access permissions.") from e

    owner = _owner_from_url(repo_url)
    if repository:
        repository.name = _repo_name(repo_url)
        repository.owner = owner
        repository.local_path = str(target)
        repository.save()
        return repository

    return Repository.objects.create(
        url=repo_url,
        name=_repo_name(repo_url),
        owner=owner,
        local_path=str(target),
    )

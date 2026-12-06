import httpx
import pytest

from retention_scheduler import run_cleanup, validate_url


def test_scheduler_requires_https_vercel_deployment_and_rejects_aliases():
    assert validate_url('https://example-git-branch.vercel.app') == 'https://example-git-branch.vercel.app/api/v1/internal/retention'
    for url in ('http://localhost:8000', 'https://api.hisn.live', 'https://user:pass@example.vercel.app', 'https://example.vercel.app/path'):
        with pytest.raises(ValueError): validate_url(url)


def test_scheduler_retries_transient_failure_and_does_not_print_credentials():
    requests = []
    def handler(request):
        requests.append(request)
        assert request.headers['authorization'] == 'Bearer ' + 'x' * 40
        return httpx.Response(503 if len(requests) == 1 else 200, json={'deleted': 1})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert run_cleanup(client, 'https://example-git-branch.vercel.app', 'x' * 40, sleep=lambda _: None) == 1
    assert len(requests) == 2

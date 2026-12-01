import pytest
import certifi

from preview_db import validate_preview_url


def test_preview_url_requires_distinct_explicit_neon_endpoints():
    url = 'postgresql://test:secret@ep-preview-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require'
    validated = validate_preview_url(url, 'ep-preview', 'ep-production')
    assert validated.host.startswith('ep-preview')
    assert validated.query['sslmode'] == 'verify-full'
    assert validated.query['sslrootcert'] == certifi.where()
    for preview, production in [('', 'ep-production'), ('ep-preview', ''), ('ep-preview', 'ep-preview'), ('ep-wrong', 'ep-production')]:
        with pytest.raises(ValueError):
            validate_preview_url(url, preview, production)


def test_preview_url_refuses_non_neon_and_unencrypted_connections():
    for url in ['sqlite:///local.db',
                'postgresql://test:secret@ep-preview.example.com/test?sslmode=require',
                'postgresql://test:secret@ep-preview.us-east-1.aws.neon.tech/test']:
        with pytest.raises(ValueError):
            validate_preview_url(url, 'ep-preview', 'ep-production')

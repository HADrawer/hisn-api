import pytest

from preview_migrate import verify_target


def test_migration_fails_closed_for_wrong_branch_or_unknown_revision():
    verify_target('br-preview', 'br-preview', '0005')
    for actual, expected, revision in [('br-main', 'br-preview', '0005'),
                                        ('br-preview', '', '0005'),
                                        ('br-preview', 'br-preview', '0004'),
                                        ('br-preview', 'br-preview', None)]:
        with pytest.raises(ValueError):
            verify_target(actual, expected, revision)

import pytest

from data.plugins import plugin, pool


class _YearInReviewPlugin(plugin.Plugin):
    name = "Year in review test"
    description = "Contributes a section"
    identifier = "test.year_in_review"

    @property
    def has_year_in_review(self) -> bool:
        return True

    def year_in_review_section(self, request, year):
        return plugin.YearInReviewSection(title="Test", stats=[plugin.YearInReviewStat(label="Things", value="3")])


class _PlainPlugin(plugin.Plugin):
    name = "Plain test"
    description = "No year in review"
    identifier = "test.plain"


@pytest.fixture
def plugin_pool():
    plugin_pool = pool.PluginPool()
    plugin_pool.discovered = True
    plugin_pool.register_plugin(_YearInReviewPlugin())
    plugin_pool.register_plugin(_PlainPlugin())
    return plugin_pool


@pytest.mark.django_db
class TestYearInReviewPlugins:
    def test_yields_enabled_plugins_with_hook(self, plugin_pool, factory):
        factory.MPlugin(identifier="test.year_in_review", enabled=True)
        factory.MPlugin(identifier="test.plain", enabled=True)

        identifiers = [p.identifier for p in plugin_pool.year_in_review_plugins()]

        assert identifiers == ["test.year_in_review"]

    def test_skips_disabled_plugins(self, plugin_pool, factory):
        factory.MPlugin(identifier="test.year_in_review", enabled=False)

        assert list(plugin_pool.year_in_review_plugins()) == []

    def test_default_hook_returns_none(self, rf):
        assert _PlainPlugin().has_year_in_review is False
        assert _PlainPlugin().year_in_review_section(rf.get("/"), 2026) is None

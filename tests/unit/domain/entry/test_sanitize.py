import pytest

from domain.entry import sanitize


class TestClean:
    @pytest.mark.parametrize(
        "html",
        [
            '<p class="lead" id="intro" lang="ja" dir="ltr" title="Hi">Text</p>',
            '<pre><code class="language-py" id="example" lang="en" dir="ltr" title="Python">x = 1</code></pre>',
            '<video src="https://example.com/a.mp4" poster="https://example.com/a.jpg" width="640"></video>',
            '<video controls=""><source src="https://example.com/a.mp4" type="video/mp4"></video>',
            '<picture><source srcset="/files/a?f=image/webp" type="image/webp"><img src="/files/a"></picture>',
        ],
    )
    def test_keeps_safe_markup(self, html):
        # Attribute order is not guaranteed, so compare the pieces.
        assert sorted(sanitize.clean(html).replace(">", " >").split()) == sorted(html.replace(">", " >").split())

    @pytest.mark.parametrize("tag", ["p", "code", "video"])
    @pytest.mark.parametrize("attribute", ["onclick", "onerror", "style", "data-controller", "hx-get"])
    def test_removes_active_attributes(self, tag, attribute):
        assert attribute not in sanitize.clean(f'<{tag} {attribute}="evil">text</{tag}>')

    @pytest.mark.parametrize("attribute", ["src", "poster"])
    @pytest.mark.parametrize("scheme", ["javascript:", "data:"])
    def test_removes_unsafe_video_urls(self, attribute, scheme):
        assert scheme not in sanitize.clean(f'<video {attribute}="{scheme}evil"></video>')

    def test_removes_iframes(self):
        assert sanitize.clean('<iframe src="https://example.com"></iframe>') == ""

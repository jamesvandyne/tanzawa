import factory

from data.wordpress import models


class Wordpress(factory.django.DjangoModelFactory):
    class Meta:
        model = models.TWordpress

    link = "https://example.com"
    base_site_url = "https://example.com"
    base_blog_url = "https://example.com"


class WordpressPost(factory.django.DjangoModelFactory):
    class Meta:
        model = models.TWordpressPost

    t_wordpress = factory.SubFactory(Wordpress)
    path = "/2020/01/01/a-post/"


class WordpressAttachment(factory.django.DjangoModelFactory):
    class Meta:
        model = models.TWordpressAttachment

    t_wordpress = factory.SubFactory(Wordpress)

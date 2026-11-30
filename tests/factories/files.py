import uuid

import factory

from data.files import models


class File(factory.django.DjangoModelFactory):
    class Meta:
        model = models.TFile

    file = factory.django.FileField(filename="photo.jpg", data=b"photo")
    uuid = factory.LazyFunction(uuid.uuid4)
    filename = "photo.jpg"
    mime_type = "image/jpeg"

    @factory.post_generation
    def posts(self, create, extracted, **kwargs):
        if create and extracted:
            self.posts.add(*extracted)

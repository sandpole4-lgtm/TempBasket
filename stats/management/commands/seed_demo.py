from django.core.management.base import BaseCommand
from django.db import transaction

from stats.demo import populate
from stats.models import Team


class Command(BaseCommand):
    help = "Создать публичный пример один раз, не трогая личные команды"

    @transaction.atomic
    def handle(self, *args, **options):
        team, created = Team.objects.get_or_create(owner=None, defaults={"name": "БК Север"})
        if created:
            populate(team)
        self.stdout.write("Пример создан." if created else "Пример уже существует.")

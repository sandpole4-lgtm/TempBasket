from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Team(models.Model):
    # Единственная команда без владельца предназначена для демонстрации.
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                 null=True, related_name="team")
    name = models.CharField("Команда", max_length=50)

    class Meta:
        constraints = [
            models.UniqueConstraint(models.Value(1), condition=Q(owner=None),
                                    name="one_public_team")
        ]

    def __str__(self):
        return self.name


class Player(models.Model):
    class Role(models.TextChoices):
        PG = "PG", "Разыгрывающий"
        SG = "SG", "Атакующий защитник"
        SF = "SF", "Лёгкий форвард"
        PF = "PF", "Тяжёлый форвард"
        C = "C", "Центровой"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="players")
    name = models.CharField("Имя и фамилия", max_length=60)
    number = models.PositiveSmallIntegerField("Номер", validators=[MaxValueValidator(99)])
    role = models.CharField("Позиция", max_length=2, choices=Role.choices)
    active = models.BooleanField("В основном составе", default=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["team", "number"], name="jersey_in_team"),
            models.CheckConstraint(condition=Q(number__lte=99), name="jersey_max"),
        ]

    def __str__(self):
        return f"№{self.number} · {self.name}"


class Game(models.Model):
    class Venue(models.TextChoices):
        HOME = "H", "Дома"
        AWAY = "A", "На выезде"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="games")
    date = models.DateField("Дата игры", default=timezone.localdate)
    opponent = models.CharField("Соперник", max_length=60)
    opponent_key = models.CharField(max_length=180, editable=False)
    venue = models.CharField("Площадка", max_length=1, choices=Venue.choices)
    against = models.PositiveSmallIntegerField("Очки соперника",
                                               validators=[MaxValueValidator(500)])

    class Meta:
        ordering = ["-date", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["team", "date", "opponent_key"],
                                    name="unique_fixture"),
        ]

    def save(self, *args, **kwargs):
        self.opponent = " ".join(self.opponent.split())
        self.opponent_key = self.opponent.casefold()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} · {self.opponent}"


class Line(models.Model):
    """Факт участия игрока в матче, даже если всё по нулям."""
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="lines")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="lines")
    twos = models.PositiveSmallIntegerField("2-очковые", default=0)
    threes = models.PositiveSmallIntegerField("3-очковые", default=0)
    shots = models.PositiveSmallIntegerField("Броски с игры", default=0)
    free = models.PositiveSmallIntegerField("Штрафные", default=0)
    rebounds = models.PositiveSmallIntegerField("Подборы", default=0)
    assists = models.PositiveSmallIntegerField("Передачи", default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["game", "player"], name="one_line"),
            models.CheckConstraint(condition=Q(shots__gte=F("twos") + F("threes")),
                                   name="valid_shots"),
        ]

    @property
    def points(self):
        return 2 * self.twos + 3 * self.threes + self.free

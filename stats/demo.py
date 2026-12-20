"""Повторяемый пример. Клубы, игроки и матчи вымышлены."""
from datetime import date, timedelta
from random import Random

from .models import Game, Line, Player

ROSTER = [
    (4, "Михаил Громов", "PG"), (7, "Артём Орлов", "SG"),
    (9, "Денис Ким", "SF"), (11, "Илья Лебедев", "PF"),
    (13, "Марк Фомин", "C"), (18, "Павел Юдин", "SG"),
    (21, "Олег Волков", "SF"), (35, "Лев Серов", "C"),
]
GAMES = [
    ("Искра", 73, 65), ("Атлас", 66, 75), ("Вектор", 82, 71),
    ("Олимп", 76, 80), ("Шторм", 84, 76), ("Факел", 91, 83),
    ("Атлас", 78, 70), ("Олимп", 69, 76), ("Искра", 86, 79),
    ("Факел", 81, 84), ("Вектор", 89, 73), ("Шторм", 96, 82),
]


def populate(team):
    rng = Random(23)
    people = [Player.objects.create(team=team, number=n, name=name, role=role)
              for n, name, role in ROSTER]
    for i, (opponent, points, against) in enumerate(GAMES):
        game = Game.objects.create(team=team, opponent=opponent, against=against,
                                   date=date(2026, 9, 5) + timedelta(days=7*i),
                                   venue="H" if i in (0, 3, 5, 6, 8, 11) else "A")
        rows = [Line(game=game, player=p) for j, p in enumerate(people)
                if j != 5 + i % 4]
        while points:
            row = rng.choices(rows, weights=[15, 23, 16, 14, 12, 9, 7, 6][:len(rows)])[0]
            value = min(points, rng.choices([1, 2, 3], [3, 8, 4])[0])
            if value == 1:
                row.free += 1
            elif value == 2:
                row.twos += 1
            else:
                row.threes += 1
            points -= value
        for line in rows:
            big = line.player.role in ("PF", "C")
            line.shots = line.twos + line.threes + rng.randint(1, 7)
            line.rebounds = rng.randint(5, 12) if big else rng.randint(1, 6)
            line.assists = rng.randint(5, 10) if line.player.role == "PG" else rng.randint(0, 4)
        Line.objects.bulk_create(rows)

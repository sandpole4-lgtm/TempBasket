"""Чистые расчёты. Здесь нет ни HTML, ни обращений к базе."""
from collections import defaultdict


def average(total, count):
    # При отсутствии наблюдений шаблон покажет прочерк.
    return round(total / count, 1) if count else None


def summarize(lines):
    made = sum(row.twos + row.threes for row in lines)
    attempts = sum(row.shots for row in lines)
    points = sum(row.points for row in lines)
    return {
        "games": len(lines),  # для одного игрока одна строка соответствует одной игре
        "points": points,
        "ppg": average(points, len(lines)),
        "rpg": average(sum(row.rebounds for row in lines), len(lines)),
        "apg": average(sum(row.assists for row in lines), len(lines)),
        "accuracy": average(100 * made, attempts),
        "made": made,
        "attempts": attempts,
    }


def scoreboard(game, lines):
    game.score = sum(row.points for row in lines)
    game.won = game.score > game.against
    return game


def report(games, players):
    """games идут от нового к старому. График читается слева направо по времени."""
    by_player = defaultdict(list)
    rows = []
    for game in games:
        lines = list(game.lines.all())
        scoreboard(game, lines)
        for line in lines:
            by_player[line.player_id].append(line)
        rows.extend(lines)

    cards = []
    for player in players:
        cards.append({"player": player, **summarize(by_player[player.pk])})
    cards.sort(key=lambda c: (c["ppg"] is not None, c["ppg"] or 0), reverse=True)

    wins = sum(game.won for game in games)
    total = sum(game.score for game in games)
    conceded = sum(game.against for game in games)
    summary = summarize(rows)
    chart = list(reversed(games[:12]))
    peak = max([max(g.score, g.against) for g in chart] + [1])
    for game in chart:
        game.height_us = round(100 * game.score / peak)
        game.height_them = round(100 * game.against / peak)

    return {
        "games": games, "cards": cards, "count": len(games),
        "leaders": [c for c in cards if c["games"]][:3],
        "wins": wins, "losses": len(games) - wins,
        "rate": average(wins * 100, len(games)),
        "scored": average(total, len(games)),
        "allowed": average(conceded, len(games)),
        "difference": average(total - conceded, len(games)),
        "accuracy": summary["accuracy"], "made": summary["made"],
        "attempts": summary["attempts"], "chart": chart,
    }
